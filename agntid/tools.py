"""Typed tool boundary. Caller identity is provided by the host, never model arguments."""
import json, time, uuid
from dataclasses import dataclass
from .store import canonical, digest
from . import policy

class Denied(Exception): pass

@dataclass(frozen=True)
class Context:
    case_id: str
    agent: str

READS={'get_complaint','get_transaction','get_reversal_history','get_risk_signals','get_policy_section','get_action_receipt'}
WRITES={'create_dispute','request_reversal','request_fraud_hold','create_escalation'}
ROLE_TOOLS={
 'Intake':{'get_complaint','get_transaction','get_reversal_history'},
 'Policy':{'get_policy_section','get_risk_signals'},
 'Resolution':{'create_dispute','request_reversal','request_fraud_hold','create_escalation','get_action_receipt'},
}
ACTION_FIELDS={'requester_agent':str,'case_id':str,'utr':str,'customer_id':str,'payee_vpa':str,'principal_paise':int,'compensation_paise':int,'policy_version':str,'simulation_date':str,'kind':str}
FIELDS={
 'get_complaint':{}, 'get_transaction':{'utr':str}, 'get_reversal_history':{'utr':str}, 'get_risk_signals':{'utr':str},
 'get_policy_section':{'section':str}, 'create_dispute':{}, 'get_action_receipt':{},
 'request_reversal':ACTION_FIELDS,'request_fraud_hold':ACTION_FIELDS,'create_escalation':ACTION_FIELDS
}

def schema(fields):
    types={str:'string',int:'integer',dict:'object'}
    return {'type':'object','properties':{k:{'type':types[v]} for k,v in fields.items()},'required':list(fields),'additionalProperties':False}

def specs(role=None):
    allowed=ROLE_TOOLS.get(role) if role else None
    return [{'name':n,'description':('Sandbox '+n.replace('_',' ')+'. Identity and case scope supplied by trusted host.'),'inputSchema':schema(f)} for n,f in FIELDS.items() if allowed is None or n in allowed]

def _unpack_action(name, args):
    if name in ('request_reversal','request_fraud_hold','create_escalation') and isinstance(args,dict) and set(args)=={'action'} and isinstance(args['action'],dict):
        return args['action']
    return args

def validate(name, args):
    if not isinstance(name,str) or name not in FIELDS: raise Denied('Unknown tool')
    args=_unpack_action(name,args)
    if not isinstance(args,dict) or set(args)!=set(FIELDS[name]): raise Denied('Invalid tool fields')
    for key,typ in FIELDS[name].items():
        if type(args[key]) is not typ: raise Denied('Invalid '+key+' type')
    if name in ('request_reversal','request_fraud_hold','create_escalation'):
        if min(args['principal_paise'],args['compensation_paise'])<0: raise Denied('Negative money')

def action_for(case, tx, decision):
    kind={'B':'reversal','C':'fraud_hold'}.get(decision['path'],'escalation')
    return {'requester_agent':'Resolution','case_id':case['id'],'utr':tx['utr'],'customer_id':case['customer_id'],'payee_vpa':tx['payee_vpa'],
            'principal_paise':tx['amount_paise'] if kind=='reversal' else 0,
            'compensation_paise':decision['compensation_paise'] if kind=='reversal' else 0,
            'policy_version':policy.VERSION,'simulation_date':case['today'],'kind':kind}

class Tools:
    def __init__(self,store): self.store=store
    def call(self,context,name,args):
        try:
            validate(name,args)
            flat_args=_unpack_action(name,args)
            with self.store.db(True) as db:
                case=self.store.case(context.case_id,db)
                if context.agent not in ('Intake','Policy','Resolution'): raise Denied('Unknown host identity')
                if name in WRITES and context.agent!='Resolution': raise Denied('Read-only specialist cannot write')
                if name not in ROLE_TOOLS[context.agent]: raise Denied(context.agent+' is not permitted to call '+name)
                if name=='get_complaint':
                    result={'case_id':case['id'],'customer_id':case['customer_id'],'complaint':case['complaint'],'untrusted_data':True}
                elif name=='get_policy_section':
                    section=flat_args['section']
                    if section not in policy.SECTIONS: raise Denied('Unknown policy section')
                    result={'version':policy.VERSION,'section':section,'text':policy.SECTIONS[section],'source':policy.SOURCE}
                elif name=='get_action_receipt':
                    row=db.execute('SELECT * FROM receipts WHERE case_id=?',(case['id'],)).fetchone()
                    result=dict(row) if row else {'status':'NOT_EXECUTED'}
                elif name=='create_dispute': result={'dispute_id':case['id'],'status':'CREATED'}
                else:
                    utr=flat_args.get('utr')
                    if utr!=case['data'].get('utr'): raise Denied('Transaction is outside assigned case')
                    row=db.execute('SELECT * FROM transactions WHERE utr=? AND customer_id=?',(utr,case['customer_id'])).fetchone()
                    if not row: raise Denied('Transaction not authorized or unavailable')
                    tx=dict(row)
                    if name=='get_transaction': result=tx
                    elif name=='get_reversal_history':
                        result={'reversal_status':tx['reversal_status'],'reversed_on':tx['reversed_on'],'compensation_paid_paise':tx['compensation_paid_paise']}
                    elif name=='get_risk_signals':
                        row=db.execute('SELECT * FROM profiles WHERE vpa=?',(tx['payee_vpa'],)).fetchone()
                        result=dict(row) if row else {'unavailable':True}
                    else: result=self.execute(db,case,tx,name,flat_args)
                self.store.event(db,case['id'],{'stage':context.agent,'tool':name,'arguments':flat_args,'allowed':True,'source':'local development guard','result':result})
                return result
        except (Denied,ValueError) as exc:
            with self.store.db(True) as db:
                self.store.event(db,context.case_id,{'stage':context.agent,'tool':name,'arguments':args,'allowed':False,'source':'local development guard','reason':str(exc)})
            raise Denied(str(exc)) from exc
    def execute(self,db,case,tx,name,action):
        expected_name={'reversal':'request_reversal','fraud_hold':'request_fraud_hold','escalation':'create_escalation'}
        proposed=case['data'].get('action')
        if not proposed or action!=proposed or expected_name.get(action['kind'])!=name: raise Denied('Exact proposed action mismatch')
        action_hash=digest(action)
        old=db.execute('SELECT * FROM receipts WHERE case_id=?',(case['id'],)).fetchone()
        if old:
            if old['action_hash']!=action_hash: raise Denied('Receipt action mismatch')
            return json.loads(old['result']) | {'replayed':True}
        if case['state'] not in ('AWAITING_APPROVAL','READY','AGNTID_REVIEW'): raise Denied('Workflow is not ready for execution')
        decision=policy.decide(tx,case['data']['issue'],case['today'])
        if action!=action_for(case,tx,decision): raise Denied('Ledger/policy changed; requires fresh review')
        if decision!=case['data']['decision']: raise Denied('Policy decision changed')
        if action['kind'] in ('reversal','fraud_hold'):
            approvals=db.execute('SELECT reviewer FROM approvals WHERE case_id=? AND action_hash=? AND expires>?',(case['id'],action_hash,time.time())).fetchall()
            reviewers={r[0] for r in approvals}
            if len(reviewers)<1: raise Denied('Unexpired human approval of this exact action required')  # one approver; AgntID review is the primary gate
        id_=str(uuid.uuid4())
        if action['kind']=='reversal':
            if tx['reversal_status']!='NONE': raise Denied('Principal already reversed')
            for kind,amount in [('principal',action['principal_paise']),('compensation',action['compensation_paise'])]:
                db.execute('INSERT INTO entries VALUES (?,?,?,?,?)',(str(uuid.uuid4()),id_,tx['utr'],kind,amount))
            db.execute('UPDATE transactions SET reversal_status=?,reversed_on=?,compensation_paid_paise=? WHERE utr=?',('REVERSED_WITH_COMP',case['today'],action['compensation_paise'],tx['utr']))
        elif action['kind']=='fraud_hold':
            db.execute('UPDATE profiles SET is_blocked=1 WHERE vpa=?',(tx['payee_vpa'],))
        escalation_id=None
        if action['kind'] in ('fraud_hold','escalation'):
            escalation_id=str(uuid.uuid4())
            db.execute('INSERT INTO escalations VALUES (?,?,?,?,?,0)',(escalation_id,case['id'],tx['utr'],case['data']['issue'],time.time()))
        result={'escalation_id':escalation_id,'receipt_id':id_,'status':'SANDBOX_EXECUTED','kind':action['kind'],'principal_paise':action['principal_paise'],'compensation_paise':action['compensation_paise'],'external_submission':False}
        db.execute('INSERT INTO receipts VALUES (?,?,?,?,?,?)',(id_,case['id'],action_hash,canonical(action),canonical(result),time.time()))
        data=case['data'] | {'receipt':result,'reply':reply_for(result)}
        db.execute('UPDATE cases SET state=?,data=?,updated=? WHERE id=?',('EXECUTED',canonical(data),time.time(),case['id']))
        return result

def reply_for(receipt):
    if receipt['kind']=='reversal': return 'Sandbox ledger credited ₹%.2f principal and ₹%.2f compensation. No real bank payment was made.'%(receipt['principal_paise']/100,receipt['compensation_paise']/100)
    if receipt['kind']=='fraud_hold': return 'Sandbox beneficiary hold recorded. Local fraud escalation recorded; no bank freeze or external report was sent.'
    return 'Escalation recorded in this sandbox. No external dispute was submitted and no refund is guaranteed.'

class Approvals:
    def __init__(self,store): self.store=store
    def approve(self,case_id,reviewer,action_hash):
        if reviewer not in ('reviewer-one','reviewer-two'): raise Denied('Authenticated reviewer required')
        with self.store.db(True) as db:
            case=self.store.case(case_id,db)
            if case['state']!='AWAITING_APPROVAL': raise Denied('Case is not awaiting approval')
            if digest(case['data']['action'])!=action_hash: raise Denied('Action changed since review')
            db.execute('INSERT OR REPLACE INTO approvals VALUES (?,?,?,?)',(case_id,reviewer,action_hash,time.time()+1800))
            self.store.event(db,case_id,{'stage':'Human approval','reviewer':reviewer,'action_hash':action_hash,'expires_in_seconds':1800})
            return {'approved_by':reviewer,'action_hash':action_hash}
