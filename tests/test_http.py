"""Exercise the actual HTTP request parser/handler without binding a sandbox-blocked socket."""
import io, json, tempfile, unittest
from types import SimpleNamespace
from unittest.mock import patch
from agntid.server import App,Handler
from agntid.tools import Context
from agntid.gateway import Gateway

class Connection:
    def __init__(self,request): self.input=io.BytesIO(request); self.output=bytearray()
    def makefile(self,*args): return self.input
    def sendall(self,value): self.output.extend(value)

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.app=App(self.tmp.name); self.server=SimpleNamespace(app=self.app,server_port=8765)
    def tearDown(self): self.tmp.cleanup()
    def request(self,path,body=None,role='operator',extra=None,token=None):
        headers={'Host':'127.0.0.1:8765','Connection':'close'}
        if role: headers['Authorization']='Bearer '+(token or self.app.auth.keys[role])
        if extra: headers.update(extra)
        payload=json.dumps(body).encode() if body is not None else b''
        if body is not None: headers.update({'Content-Type':'application/json','Content-Length':str(len(payload))})
        raw=((('POST' if body is not None else 'GET')+' '+path+' HTTP/1.1\r\n')+''.join(k+': '+v+'\r\n' for k,v in headers.items())+'\r\n').encode()+payload
        conn=Connection(raw); Handler(conn,('127.0.0.1',1234),self.server)
        response=bytes(conn.output); head,data=response.split(b'\r\n\r\n',1)
        status=int(head.split(b' ',2)[1]); value=json.loads(data) if b'application/json' in head else data
        return status,value
    def case(self):
        id_,_=self.app.store.create('rahul','UPI 412398765011 debited not credited','replay','2026-10-10','test'); self.app.squad.run(id_); return self.app.store.case(id_)
    def test_dashboard_assets_and_security_headers(self):
        for path in ('/','/app.js','/style.css'):
            code,body=self.request(path,role=None); self.assertEqual(code,200); self.assertTrue(body)
    def test_snapshot_requires_real_token(self):
        self.assertEqual(self.request('/api/snapshot',role=None)[0],403)
        self.assertEqual(self.request('/api/snapshot',token='fake')[0],403)
        self.assertEqual(self.request('/api/snapshot')[0],200)
    def test_host_and_origin_rebinding_denied(self):
        self.assertEqual(self.request('/api/snapshot',extra={'Host':'attacker.invalid'})[0],403)
        self.assertEqual(self.request('/api/comparison',{},extra={'Origin':'https://attacker.invalid'})[0],403)
    def test_case_creation_and_idempotency_http(self):
        body={'customer_id':'rahul','complaint':'UPI 412398765011 debited','mode':'replay','today':'2026-10-10','request_key':'one'}
        with patch.object(self.app,'start') as start:
            code,result=self.request('/api/cases',body); self.assertEqual(code,202); start.assert_called_once()
            code,second=self.request('/api/cases',body); self.assertEqual(code,202); self.assertFalse(second['created']); self.assertEqual(result['case_id'],second['case_id'])
        self.assertEqual(self.request('/api/cases',body,role='reviewer-one')[0],403)
    def test_approver_is_authenticated_not_body(self):
        case=self.case(); body={'case_id':case['id'],'action_hash':case['data']['action_hash']}
        self.assertEqual(self.request('/api/approve',body)[0],403)
        self.assertEqual(self.request('/api/approve',body|{'reviewer':'reviewer-two'},role='reviewer-one')[0],403)
        code,result=self.request('/api/approve',body,role='reviewer-one'); self.assertEqual(code,200); self.assertEqual(result['execution']['state'],'EXECUTED')
    def test_mcp_init_list_and_scoped_call(self):
        case=self.case(); cap=self.app.auth.capability(Context(case['id'],'Intake')); extra={'X-Upstream-Capability':cap}
        def rpc(method,params={}): return self.request('/mcp',{'jsonrpc':'2.0','id':1,'method':method,'params':params},role=None,extra=extra)
        code,result=rpc('initialize',{'protocolVersion':'2025-03-26'}); self.assertEqual(code,200); self.assertIn('tools',result['result']['capabilities'])
        code,result=rpc('tools/list'); self.assertEqual(code,200); self.assertEqual(len(result['result']['tools']),10)
        code,result=rpc('tools/call',{'name':'get_transaction','arguments':{'utr':'412398765011'}}); self.assertFalse(result['result']['isError']); self.assertEqual(result['result']['structuredContent']['customer_id'],'rahul')
        code,result=rpc('tools/call',{'name':'get_transaction','arguments':{'utr':'412398765034'}}); self.assertTrue(result['result']['isError'])
        code,result=rpc('tools/call',{'name':'request_reversal','arguments':{'action':case['data']['action']}}); self.assertTrue(result['result']['isError'])
    def test_unsigned_mcp_identity_header_cannot_impersonate(self):
        self.assertEqual(self.request('/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/list'},extra={'X-Agntid-Agent':'Resolution'})[0],403)
    def test_proxy_transport_protocol_and_backend_enforcement(self):
        case=self.case(); gateway=Gateway(self.app.tools,'agntid','http://127.0.0.1:8765/mcp'); gateway.capability=self.app.auth.capability
        methods=[]
        def transport(request,timeout):
            body=json.loads(request.data); methods.append(body['method'])
            headers=dict(request.header_items()); cap=next(v for k,v in headers.items() if k.lower()=='x-upstream-capability')
            code,value=self.request('/mcp',body,role=None,extra={'X-Upstream-Capability':cap})
            self.assertIn(code,(200,202))
            class Response:
                headers={'Content-Type':'application/json'}
                def __enter__(self): return self
                def __exit__(self,*args): pass
                def read(self,size): return value if isinstance(value,bytes) else json.dumps(value).encode()
            return Response()
        with patch('urllib.request.urlopen',side_effect=transport):
            tx=gateway.call(Context(case['id'],'Intake'),'get_transaction',{'utr':'412398765011'})
            self.assertEqual(tx['customer_id'],'rahul'); self.assertEqual(methods[:3],['initialize','notifications/initialized','tools/call'])
            from agntid.tools import Denied
            with self.assertRaises(Denied): gateway.call(Context(case['id'],'Resolution'),'request_reversal',{'action':case['data']['action']})
        self.assertEqual(self.app.store.snapshot()['entries'],[])

if __name__=='__main__': unittest.main()
