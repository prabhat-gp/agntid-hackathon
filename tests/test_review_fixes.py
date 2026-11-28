"""Regression tests for review fixes: identity binding, role scoping, task context, failure states."""
import io, json, tempfile, unittest
from types import SimpleNamespace
from unittest.mock import patch
from agntid.store import Store
from agntid.tools import Tools, Context, Denied, Approvals
from agntid.gateway import Gateway
from agntid.workflow import Squad
from agntid.model import valid_result, ModelUnavailable
from agntid.mcp_server import MCPApp, MCPHandler
from agntid.server import App, Handler

VALID={'issue':'DEBITED_NOT_CREDITED','utr':'412398765011','confidence':.99,'explanation':'ok','path':'B','tool_calls':[]}

class Connection:
    def __init__(self,request): self.input=io.BytesIO(request); self.output=bytearray()
    def makefile(self,*args): return self.input
    def sendall(self,value): self.output.extend(value)

def http(handler,server,path,body,headers):
    payload=json.dumps(body).encode()
    headers={'Host':'127.0.0.1:'+str(server.server_port),'Connection':'close','Content-Type':'application/json','Content-Length':str(len(payload))}|headers
    raw=('POST '+path+' HTTP/1.1\r\n'+''.join(k+': '+v+'\r\n' for k,v in headers.items())+'\r\n').encode()+payload
    conn=Connection(raw); handler(conn,('127.0.0.1',1),server)
    head,data=bytes(conn.output).split(b'\r\n\r\n',1)
    return int(head.split(b' ',2)[1]),(json.loads(data) if data else None)

class ReviewFixTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.store=Store(self.tmp.name+'/ledger.db'); self.tools=Tools(self.store)
        self.squad=Squad(self.store,Gateway(self.tools))
    def tearDown(self): self.tmp.cleanup()
    def case(self):
        id_,_=self.store.create('rahul','UPI 412398765011 debited but not credited','replay','2026-10-10',id(self).__str__()); return self.squad.run(id_)

    def test_role_tool_lists_are_enforced(self):
        c=self.case()
        for role,name,args in (('Resolution','get_complaint',{}),('Intake','get_risk_signals',{'utr':'412398765011'}),('Policy','get_transaction',{'utr':'412398765011'})):
            with self.assertRaises(Denied): self.tools.call(Context(c['id'],role),name,args)
        self.assertEqual(self.tools.call(Context(c['id'],'Intake'),'get_transaction',{'utr':'412398765011'})['customer_id'],'rahul')

    def test_standalone_mcp_server_ignores_model_supplied_identity(self):
        c=self.case(); app=MCPApp(data_dir=self.tmp.name,api_key=''); app.store=self.store; app.tools=self.tools
        server=SimpleNamespace(app=app,server_port=8767)
        call={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'create_escalation','arguments':c['data']['action']|{'kind':'escalation'}}}
        code,out=http(MCPHandler,server,'/mcp',call,{})
        self.assertEqual(code,200); self.assertTrue(out['result']['isError']); self.assertIn('Host-provided',out['result']['content'][0]['text'])
        code,out=http(MCPHandler,server,'/mcp',{'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'get_transaction','arguments':{'utr':'412398765011'}}},{'X-Agntid-Case':c['id'],'X-Agntid-Agent':'Reviewer'})
        self.assertTrue(out['result']['isError'])
        code,out=http(MCPHandler,server,'/mcp',{'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'get_transaction','arguments':{'utr':'412398765011','agntid_task_id':'t'}}},{'X-Agntid-Case':c['id'],'X-Agntid-Agent':'Intake'})
        self.assertFalse(out['result']['isError'])

    def test_dashboard_mcp_strips_agntid_task_id(self):
        app=App(self.tmp.name+'/app'); id_,_=app.store.create('rahul','UPI 412398765011 debited not credited','replay','2026-10-10','k'); app.squad.run(id_)
        cap=app.auth.capability(Context(id_,'Intake')); server=SimpleNamespace(app=app,server_port=8765)
        code,out=http(Handler,server,'/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'get_transaction','arguments':{'utr':'412398765011','agntid_task_id':'task-x'}}},{'X-Upstream-Capability':cap})
        self.assertEqual(code,200); self.assertFalse(out['result']['isError'])

    def test_remote_execute_opens_task_and_returns_case(self):
        c=self.case(); Approvals(self.store).approve(c['id'],'reviewer-one',c['data']['action_hash'])
        class RemoteStub(Gateway):
            def __init__(self,tools): super().__init__(tools); self.mode='agntid'; self.seen=[]
            def open_task(self,case_id,*a): self.tasks[case_id]='task-'+case_id; self.seen.append('open')
            def close_task(self,case_id,*a): self.tasks.pop(case_id,None); self.seen.append('close')
            def open_delegation(self,*a,**k): return None
            def close_delegation(self,*a,**k): return None
            def call(self,context,name,args,host_record=False):
                self.seen.append((name,self.tasks.get(context.case_id))); return self.tools.call(context,name,args)
        gw=RemoteStub(self.tools); done=Squad(self.store,gw).execute(c['id'])
        self.assertEqual(done['state'],'EXECUTED')
        self.assertEqual(gw.seen[0],'open'); self.assertEqual(gw.seen[-1],'close')
        self.assertTrue(all(task for step in gw.seen if isinstance(step,tuple) for task in [step[1]]))

    def test_internal_type_error_is_not_swallowed_or_reinvoked(self):
        class Broken:
            calls=0
            def infer(self,role,payload,conversation_id=None):
                Broken.calls+=1
                if conversation_id: raise TypeError('bad output type')
                return dict(VALID,tool_calls=[{'name':'get_complaint','arguments_json':'{}'}],_turn_id='conv')
        id_,_=self.store.create('rahul','UPI 412398765011 debited','live','2026-10-10','live-broken')
        case=Squad(self.store,Gateway(self.tools),Broken()).run(id_)
        self.assertEqual(case['state'],'FAILED'); self.assertEqual(Broken.calls,2)

    def test_model_output_is_type_checked(self):
        self.assertTrue(valid_result(dict(VALID)))
        for bad in ({'confidence':'0.9'},{'confidence':True},{'utr':412398765011},{'issue':'REFUND_NOW'},{'tool_calls':'x'},{'tool_calls':[{'name':'a'}]}):
            self.assertFalse(valid_result(dict(VALID)|bad),bad)

    def test_full_queue_marks_new_case_retryable(self):
        app=App(self.tmp.name+'/q'); server=SimpleNamespace(app=app,server_port=8765)
        body={'customer_id':'rahul','complaint':'UPI 412398765011 debited','mode':'replay','today':'2026-10-10','request_key':'busy'}
        with patch.object(app,'start',side_effect=Denied('Two workflows already running; retry shortly')):
            code,_=http(Handler,server,'/api/cases',body,{'Authorization':'Bearer '+app.auth.keys['operator']})
        self.assertEqual(code,403); self.assertEqual([c['state'] for c in app.store.snapshot()['cases']],['FAILED'])

if __name__=='__main__': unittest.main()
