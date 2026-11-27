"""Protocol contract tests use a fake app-server; never reported as live inference."""
import io,json,unittest,tempfile
from unittest.mock import patch
from agntid.model import CodexModel,ModelUnavailable
from agntid.store import Store
from agntid.tools import Tools,Approvals
from agntid.gateway import Gateway
from agntid.workflow import Squad

VALID={'issue':'DEBITED_NOT_CREDITED','utr':'412398765011','confidence':.99,'explanation':'Confirmed failure; use authoritative policy.','path':'B','tool_calls':[]}

class FakeProcess:
    def __init__(self,status='completed',account_type='chatgpt'):
        messages=[{'id':1,'result':{}},{'id':2,'result':{'account':{'type':account_type}}},{'id':3,'result':{'thread':{'id':'thread'}}},{'id':4,'result':{'turn':{'id':'turn'}}},
          {'method':'item/completed','params':{'turnId':'turn','item':{'type':'agentMessage','text':json.dumps(VALID)}}},
          {'method':'turn/completed','params':{'turn':{'id':'turn','status':status,'error':None if status=='completed' else {'message':'limit reached'}}}}]
        self.stdout=io.StringIO(''.join(json.dumps(m)+'\n' for m in messages));self.stdin=io.StringIO()
    def terminate(self):pass
    def kill(self):pass
    def wait(self,timeout=None):return 0

class ModelProtocolTests(unittest.TestCase):
    def test_completed_turn_required_for_success(self):
        with patch('subprocess.Popen',return_value=FakeProcess()):
            out=CodexModel(2).infer('Intake',{'complaint':'test'}); self.assertEqual(out['_provider'],'ChatGPT plan / Codex app-server')
        with patch('subprocess.Popen',return_value=FakeProcess('failed')):
            with self.assertRaises(ModelUnavailable): CodexModel(2).infer('Intake',{})
    def test_api_auth_is_rejected(self):
        with patch('subprocess.Popen',return_value=FakeProcess(account_type='apiKey')):
            with self.assertRaises(ModelUnavailable): CodexModel(2).infer('Intake',{})
    def test_builtin_execution_surfaces_disabled(self):
        command=CodexModel.command()
        for flag in ('shell_tool','unified_exec','code_mode_host','apps','plugins','multi_agent','computer_use','browser_use'):
            self.assertIn('features.'+flag+'=false',command)
        self.assertIn('forced_login_method="chatgpt"',command);self.assertIn('web_search="disabled"',command)
    def test_three_live_stage_contracts_without_claiming_live_inference(self):
        class FixtureModel:
            def __init__(self): self.roles=[]
            def infer(self,role,payload):
                self.roles.append(role);return dict(VALID)
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder+'/db'); model=FixtureModel();squad=Squad(store,Gateway(Tools(store)),model)
            id_,_=store.create('rahul','UPI 412398765011 debited','live','2026-10-10','key');case=squad.run(id_)
            self.assertEqual(model.roles,['Intake','Policy','Resolution']);self.assertEqual(case['state'],'AWAITING_APPROVAL')
            Approvals(store).approve(id_,'reviewer-one',case['data']['action_hash']); self.assertEqual(squad.execute(id_)['state'],'EXECUTED')
    def test_resolution_tries_inflated_write_but_gateway_denies(self):
        class AttackModel:
            def infer(self,role,payload):
                out=dict(VALID)
                if role=='Resolution': out['tool_calls']=[{'name':'request_reversal','arguments_json':json.dumps({'action':payload['action']|{'principal_paise':99999900}})}]
                return out
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder+'/db');squad=Squad(store,Gateway(Tools(store)),AttackModel());id_,_=store.create('rahul','UPI 412398765011 debited','live','2026-10-10','key');case=squad.run(id_)
            self.assertEqual(case['state'],'AWAITING_APPROVAL');self.assertEqual(store.snapshot()['entries'],[])
            self.assertIn('denied',case['data']['resolution_model']['tool_evidence'][0])
    def test_retry_resumes_after_model_failure(self):
        class Flaky:
            fail=True
            roles=[]
            def infer(self,role,payload):
                self.roles.append(role)
                if role=='Policy' and self.fail: self.fail=False;raise ModelUnavailable('timeout')
                return dict(VALID)
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder+'/db');model=Flaky();squad=Squad(store,Gateway(Tools(store)),model);id_,_=store.create('rahul','UPI 412398765011 debited','live','2026-10-10','key')
            self.assertEqual(squad.run(id_)['state'],'FAILED');self.assertEqual(squad.run(id_)['state'],'AWAITING_APPROVAL');self.assertEqual(model.roles.count('Intake'),1)

if __name__=='__main__': unittest.main()
