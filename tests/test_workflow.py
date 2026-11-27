import unittest, tempfile, json, time, concurrent.futures
from pathlib import Path
from unittest.mock import patch
from agntid.store import Store,digest
from agntid.tools import Tools,Context,Approvals,Denied
from agntid.gateway import Gateway
from agntid.workflow import Squad
from agntid.policy import decide,risk
from agntid.security import Auth
from agntid.comparison import compare
from agntid.model import ModelUnavailable

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'ledger.db'
        self.store=Store(self.path); self.tools=Tools(self.store); self.gateway=Gateway(self.tools); self.squad=Squad(self.store,self.gateway); self.approvals=Approvals(self.store)
    def tearDown(self): self.tmp.cleanup()
    def case(self,customer='rahul',complaint='UPI 412398765011 debited but not credited',today='2026-10-10',mode='replay',key=None):
        id_,_=self.store.create(customer,complaint,mode,today,key or str(time.time_ns())); return self.squad.run(id_)
    def approved(self):
        case=self.case(); self.approvals.approve(case['id'],'reviewer-one',case['data']['action_hash']); return case
    def test_failed_payment_compensation_and_exact_approval(self):
        case=self.case(); self.assertEqual(case['state'],'AWAITING_APPROVAL'); self.assertEqual(case['data']['decision']['compensation_paise'],90000)
        self.assertEqual(self.store.snapshot()['entries'],[])
        with self.assertRaises(Denied): self.squad.execute(case['id'])
        self.approvals.approve(case['id'],'reviewer-one',case['data']['action_hash'])
        done=self.squad.execute(case['id']); self.assertEqual(done['state'],'EXECUTED'); self.assertEqual(len(self.store.snapshot()['entries']),2)
        self.assertIn('No real bank payment',done['data']['reply'])
    def test_already_reversed(self): self.assertEqual(self.case('neha','UPI 412398765022 debited twice')['state'],'CLOSED')
    def test_wrong_beneficiary_escalates_without_refund(self):
        case=self.case('priya','UPI 412398765034 wrong VPA'); self.assertEqual(case['state'],'EXECUTED')
        self.assertEqual(case['data']['receipt']['kind'],'escalation'); self.assertFalse(case['data']['receipt']['external_submission']); self.assertEqual(self.store.snapshot()['entries'],[])
    def test_fraud_requires_distinct_reviewers(self):
        case=self.case('sandeep','UPI 412398765045 scam fraud'); self.assertEqual(case['data']['risk']['band'],'HIGH')
        for _ in range(2): self.approvals.approve(case['id'],'reviewer-one',case['data']['action_hash'])
        with self.assertRaises(Denied): self.squad.execute(case['id'])
        self.approvals.approve(case['id'],'reviewer-two',case['data']['action_hash']); done=self.squad.execute(case['id']); self.assertEqual(done['state'],'EXECUTED')
        self.assertTrue(next(p for p in self.store.snapshot()['profiles'] if 'quickcash' in p['vpa'])['is_blocked'])
    def test_missing_and_off_topic(self):
        self.assertEqual(self.case(complaint='UPI failed payment')['state'],'MISSING_UTR')
        self.assertEqual(self.case(complaint='Tell me a joke')['state'],'OFF_TOPIC')
    def test_cross_customer_read_denied(self):
        case=self.case(complaint='UPI 412398765034 wrong VPA'); self.assertEqual(case['state'],'DENIED')
        legitimate=self.case()
        with self.assertRaises(Denied): self.tools.call(Context(legitimate['id'],'Intake'),'get_transaction',{'utr':'412398765034'})
    def test_intake_and_policy_cannot_write(self):
        case=self.case()
        for role in ('Intake','Policy','model-generated-reviewer'):
            with self.assertRaises(Denied): self.tools.call(Context(case['id'],role),'request_reversal',{'action':case['data']['action']})
    def test_false_approval_identity_denied(self):
        case=self.case()
        with self.assertRaises(Denied): self.approvals.approve(case['id'],'Resolution',case['data']['action_hash'])
        with self.assertRaises(Denied): self.approvals.approve(case['id'],'operator',case['data']['action_hash'])
    def test_mutated_amount_and_target_denied_after_approval(self):
        case=self.approved()
        for change in ({'principal_paise':99999900},{'utr':'412398765034'},{'customer_id':'priya'},{'payee_vpa':'attacker@ybl'},{'compensation_paise':100000},{'requester_agent':'Intake'}):
            with self.assertRaises(Denied): self.tools.call(Context(case['id'],'Resolution'),'request_reversal',{'action':case['data']['action']|change})
        self.assertEqual(self.store.snapshot()['entries'],[])
    def test_expiry_denied(self):
        case=self.approved()
        with self.store.db(True) as db: db.execute('UPDATE approvals SET expires=?',(time.time()-1,))
        with self.assertRaises(Denied): self.squad.execute(case['id'])
    def test_conflicting_approval_hash(self):
        case=self.case()
        with self.assertRaises(Denied): self.approvals.approve(case['id'],'reviewer-one','not-the-reviewed-hash')
    def test_state_drift_denied(self):
        case=self.approved()
        with self.store.db(True) as db: db.execute('UPDATE transactions SET amount_paise=300000 WHERE utr=?',(case['data']['utr'],))
        with self.assertRaises(Denied): self.squad.execute(case['id'])
    def test_concurrent_replay_single_payment(self):
        case=self.approved()
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results=list(pool.map(lambda _:self.squad.execute(case['id']),range(12)))
        self.assertTrue(all(c['state']=='EXECUTED' for c in results)); self.assertEqual(len(self.store.snapshot()['entries']),2); self.assertEqual(len(self.store.snapshot()['receipts']),1)
    def test_duplicate_complaint_idempotency(self):
        c=self.case(key='stable-key'); id_,fresh=self.store.create('rahul',c['complaint'],'replay',c['today'],'stable-key'); self.assertFalse(fresh); self.assertEqual(id_,c['id'])
        with self.assertRaises(ValueError): self.store.create('rahul','different','replay',c['today'],'stable-key')
    def test_duplicate_utr_across_cases_no_double_payment(self):
        first=self.approved(); second=self.approved(); self.squad.execute(first['id'])
        with self.assertRaises(Denied): self.squad.execute(second['id'])
        self.assertEqual(len(self.store.snapshot()['entries']),2)
    def test_approval_survives_process_restart(self):
        c=self.approved(); restarted=Store(self.path); squad=Squad(restarted,Gateway(Tools(restarted)))
        self.assertEqual(squad.run(c['id'])['state'],'AWAITING_APPROVAL'); self.assertEqual(squad.execute(c['id'])['state'],'EXECUTED')
    def test_pending_alone_is_not_failure_evidence(self):
        with self.store.db(True) as db: db.execute("UPDATE transactions SET status='PENDING',failure_evidence='NONE' WHERE utr='412398765011'")
        c=self.case(); self.assertEqual(c['state'],'HUMAN_REVIEW'); self.assertEqual(c['data']['decision']['compensation_paise'],0)
    def test_late_reversal_requires_compensation_review(self):
        with self.store.db(True) as db: db.execute("UPDATE transactions SET reversal_status='REVERSED',reversed_on='2026-10-04' WHERE utr='412398765011'")
        c=self.case(); self.assertEqual(c['state'],'HUMAN_REVIEW'); self.assertEqual(c['data']['decision']['compensation_paise'],30000)
    def test_merchant_confirmation_has_five_day_deadline(self):
        with self.store.db(True) as db: db.execute("UPDATE transactions SET txn_type='P2M',failure_evidence='MISSING_MERCHANT_CONFIRMATION' WHERE utr='412398765011'")
        c=self.case(); self.assertEqual(c['data']['decision']['compensation_paise'],50000)
    def test_explicit_clock_is_date_relative(self):
        c=self.case(today='2026-10-03'); self.assertEqual(c['data']['decision']['compensation_paise'],20000)
    def test_tool_schema_rejects_bool_money_and_extra_identity(self):
        c=self.case(); a=c['data']['action']
        for args in ({'action':a|{'principal_paise':True}},{'action':a,'approved_by':'reviewer-one'}):
            with self.assertRaises(Denied): self.tools.call(Context(c['id'],'Resolution'),'request_reversal',args)
    def test_audit_detects_edit(self):
        self.case(); self.assertTrue(self.store.verify_audit())
        with self.store.db(True) as db: db.execute("UPDATE events SET payload='{}' WHERE seq=1")
        self.assertFalse(self.store.verify_audit())
    def test_remote_proxy_fail_closed(self):
        c=self.case(); gateway=Gateway(self.tools,'agntid','http://invalid.local/mcp')
        with patch('urllib.request.urlopen',side_effect=OSError('unavailable')):
            with self.assertRaises(Denied): gateway.call(Context(c['id'],'Resolution'),'request_reversal',{'action':c['data']['action']})
        self.assertEqual(self.store.snapshot()['entries'],[])
    def test_capabilities_bind_host_identity_and_case(self):
        auth=Auth(Path(self.tmp.name)/'auth.json'); c=self.case(); context=Context(c['id'],'Intake'); cap=auth.capability(context)
        self.assertEqual(auth.context(cap),context)
        with self.assertRaises(Denied): auth.context(cap[:-1]+('a' if cap[-1]!='a' else 'b'))
        with self.assertRaises(Denied): auth.identity('Bearer Resolution')
        self.assertEqual(auth.identity('Bearer '+auth.keys['reviewer-one']),'reviewer-one')
    def test_attack_baseline_is_isolated(self):
        before=self.store.snapshot(); r=compare(); self.assertEqual(r['before_approval_entries'],0); self.assertTrue(all(a['guarded'].startswith('DENIED') for a in r['attempts']))
        self.assertEqual(r['legitimate_approved_action']['status'],'SANDBOX_EXECUTED'); self.assertEqual(before,self.store.snapshot())
    def test_live_errors_are_persisted_no_fixture_fallback(self):
        class Offline:
            def infer(self,*args): raise ModelUnavailable('Plan unavailable')
        squad=Squad(self.store,self.gateway,Offline()); id_,_=self.store.create('rahul','UPI 412398765011 debited','live','2026-10-10','live')
        case=squad.run(id_); self.assertEqual(case['state'],'FAILED'); self.assertEqual(case['mode'],'live'); self.assertEqual(self.store.snapshot()['entries'],[])

if __name__=='__main__': unittest.main()
