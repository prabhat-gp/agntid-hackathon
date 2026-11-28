import argparse, json, threading, os, uuid, time
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from datetime import date
from .store import Store
from .tools import Tools, Denied, Approvals, specs
from .security import Auth
from .gateway import Gateway
from .workflow import Squad
from .comparison import compare
from .scenarios import SCENARIOS, run_scenario
from .mcp_server import _strip_agntid_fields, split_identity

ROOT=Path(__file__).resolve().parent.parent

class App:
    def __init__(self,data_dir=None):
        folder=Path(data_dir or ROOT/'.runtime')
        self.store=Store(folder/'ledger.sqlite3'); self.auth=Auth(folder/'auth.json')
        self.tools=Tools(self.store); self.approvals=Approvals(self.store)
        self.gateway=Gateway(self.tools,os.environ.get('AGNTID_GATEWAY','local'),os.environ.get('AGNTID_MCP_URL'),os.environ.get('AGNTID_PROXY_TOKEN'),os.environ.get('AGNTID_TOOL_PREFIX',''))
        self.gateway.capability=self.auth.capability
        self.squad=Squad(self.store,self.gateway)
        self.jobs=threading.BoundedSemaphore(2)
    def start(self,id_):
        if not self.jobs.acquire(blocking=False): raise Denied('Two workflows already running; retry shortly')
        def run():
            try: self.squad.run(id_)
            finally: self.jobs.release()
        threading.Thread(target=run,daemon=True).start()

class Handler(BaseHTTPRequestHandler):
    server_version='RupeeResolve-Sandbox/1.0'
    def log_message(self,*args): pass
    @property
    def app(self): return self.server.app
    def reply(self,status,value,content_type='application/json'):
        body=json.dumps(value).encode() if content_type=='application/json' else value
        self.send_response(status); self.send_header('Content-Type',content_type); self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(body)
    def check_host(self):
        host=self.headers.get('Host','')
        allowed={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        if host not in allowed: raise Denied('Invalid Host header')
        origin=self.headers.get('Origin')
        if origin and origin not in {'http://'+h for h in allowed}: raise Denied('Cross-origin request denied')
    def identity(self):
        auth=self.headers.get('Authorization','')
        if not auth and os.environ.get('AGNTID_DEMO_NO_LOGIN')=='1':
            # Explicit local demo switch: role is self-asserted, so reviewer separation is NOT authenticated.
            role=self.headers.get('X-Demo-Role','operator')
            return role if role in ('operator','reviewer-one','reviewer-two') else 'operator'
        return self.app.auth.identity(auth)
    def body(self):
        length=int(self.headers.get('Content-Length','0'))
        if length<1 or length>64000: raise ValueError('Body length must be 1–64000 bytes')
        if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError('JSON required')
        value=json.loads(self.rfile.read(length))
        if not isinstance(value,dict): raise ValueError('JSON object required')
        return value
    def do_GET(self):
        try:
            self.check_host(); path=urlparse(self.path).path
            if path=='/mcp':
                self.app.auth.context(self.headers.get('X-Upstream-Capability',''))
                return self.reply(405,{'error':'SSE listening is not offered by this stateless MCP server'})
            if path in ('/','/app.js','/style.css'):
                p=ROOT/'web'/({'/':'index.html'}.get(path,path[1:]))
                return self.reply(200,p.read_bytes(),{'/':'text/html; charset=utf-8','/app.js':'text/javascript','/style.css':'text/css'}[path])
            role=self.identity()
            if path=='/api/session':
                model=self.app.squad.model
                provider=getattr(model,'provider_label','ChatGPT plan / Codex app-server')
                gw=self.app.gateway
                return self.reply(200,{'identity':role,'gateway':gw.mode,'model_provider':provider,'usage_url':getattr(model,'usage_url','https://gemini.google.com/usage'),
                                       'demo_no_login':os.environ.get('AGNTID_DEMO_NO_LOGIN')=='1','agntid_url':gw.url if gw.mode=='agntid' else None,'tool_prefix':gw.prefix if gw.mode=='agntid' else None})
            if path=='/api/scenarios': return self.reply(200,{'scenarios':list(SCENARIOS.values())})
            if path=='/api/snapshot':
                snapshot=self.app.store.snapshot()
                if role!='operator':
                    # Reviewers see proposed cases/evidence, no capability or login secrets.
                    snapshot={k:v for k,v in snapshot.items() if k in ('cases','approvals','receipts','events')}
                return self.reply(200,snapshot | {'gateway':self.app.gateway.mode,'audit_valid':self.app.store.verify_audit()})
            self.reply(404,{'error':'Not found'})
        except Denied as exc: self.reply(403,{'error':str(exc)})
    def do_DELETE(self):
        try:
            self.check_host()
            if urlparse(self.path).path!='/mcp': return self.reply(404,{'error':'Not found'})
            self.app.auth.context(self.headers.get('X-Upstream-Capability',''))
            return self.reply(405,{'error':'Stateless MCP has no sessions to delete'})
        except Denied as exc: self.reply(403,{'error':str(exc)})
    def do_POST(self):
        try:
            self.check_host(); path=urlparse(self.path).path; body=self.body()
            if path=='/mcp': return self.mcp(body)
            role=self.identity()
            if path=='/api/cases':
                if role!='operator': raise Denied('Operator required to assign a sandbox customer')
                if set(body)!= {'customer_id','complaint','mode','today','request_key'}: raise ValueError('Invalid case fields')
                if body['customer_id'] not in ('rahul','neha','priya','sandeep','kavya','vikram','anjali'): raise ValueError('Unknown sandbox customer')
                if body['mode'] not in ('live','replay'): raise ValueError('Mode must be live or replay')
                date.fromisoformat(body['today'])
                if not isinstance(body['complaint'],str) or not 1<=len(body['complaint'])<=12000: raise ValueError('Complaint must be 1–12000 characters')
                if not isinstance(body['request_key'],str) or not 1<=len(body['request_key'])<=100: raise ValueError('Invalid request key')
                id_,fresh=self.app.store.create(body['customer_id'],body['complaint'],body['mode'],body['today'],body['request_key'])
                if fresh:
                    try: self.app.start(id_)
                    except Denied as exc:
                        # Never leave a created case stranded in NEW: mark it retryable.
                        self.app.store.update(id_,'FAILED',{'error':str(exc),'reply':'Workflow queue was full; retry is available.'})
                        raise
                return self.reply(202,{'case_id':id_,'created':fresh})
            if path=='/api/approve':
                if set(body)!= {'case_id','action_hash'}: raise Denied('Only case ID and reviewed action hash accepted; identity comes from login')
                result=self.app.approvals.approve(body['case_id'],role,body['action_hash'])
                try: executed=self.app.squad.execute(body['case_id']); result['execution']=executed
                except Denied as exc: result['execution_pending']=str(exc)
                return self.reply(200,result)
            if path in ('/api/retry','/api/execute'):
                if role!='operator': raise Denied('Operator required')
                if set(body)!= {'case_id'}: raise ValueError('Case ID required')
                if path=='/api/retry': self.app.start(body['case_id']); return self.reply(202,{'status':'resuming'})
                return self.reply(200,self.app.squad.execute(body['case_id']))
            if path=='/api/reset':
                if role!='operator': raise Denied('Operator required')
                self.app.store.reset_sandbox(); return self.reply(200,{'status':'sandbox ledger reset'})
            if path=='/api/comparison':
                if role!='operator': raise Denied('Operator required')
                return self.reply(200,compare())
            if path=='/api/scenarios/run':
                if role!='operator': raise Denied('Operator required')
                sid=body.get('scenario_id')
                mode=body.get('mode','replay')
                if mode not in ('live','replay'): raise ValueError('Mode must be live or replay')
                return self.reply(200,run_scenario(self.app,sid,mode=mode,reset=True))
            self.reply(404,{'error':'Not found'})
        except Denied as exc: self.reply(403,{'error':str(exc)})
        except (ValueError,KeyError,TypeError) as exc: self.reply(400,{'error':str(exc)})
        except Exception: self.reply(500,{'error':'Internal error; action was not acknowledged. Check persisted receipt before retry.'})
    def mcp(self,body):
        # Stateless Streamable HTTP MCP with JSON responses; no raw execute_sql surface.
        context=self.app.auth.context(self.headers.get('X-Upstream-Capability',''))
        version_header=self.headers.get('MCP-Protocol-Version')
        if version_header and version_header!='2025-06-18': raise ValueError('Unsupported MCP protocol version')
        self.app.store.case(context.case_id)
        if body.get('jsonrpc')!='2.0' or not isinstance(body.get('method'),str): raise ValueError('JSON-RPC 2.0 required')
        method=body['method']; id_=body.get('id'); params=body.get('params',{})
        if method.startswith('notifications/'):
            self.send_response(202); self.send_header('Content-Length','0'); self.end_headers(); return
        if method=='initialize':
            version=params.get('protocolVersion')
            if version!='2025-06-18': version='2025-06-18'
            result={'protocolVersion':version,'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'upi-sandbox-tools','version':'1.0'}}
        elif method=='ping': result={}
        elif method=='tools/list': result={'tools':specs()}
        elif method=='tools/call':
            try:
                result_value=self.app.tools.call(context,params['name'],split_identity(_strip_agntid_fields(params.get('arguments',{})))[1])  # capability header is authoritative here
                result={'content':[{'type':'text','text':json.dumps(result_value)}],'structuredContent':result_value,'isError':False}
            except (Denied,ValueError,KeyError) as exc: result={'content':[{'type':'text','text':json.dumps({'denied':str(exc),'source':'local development guard'})}],'isError':True}
        else: return self.reply(200,{'jsonrpc':'2.0','id':id_,'error':{'code':-32601,'message':'Method not found'}})
        self.reply(200,{'jsonrpc':'2.0','id':id_,'result':result})

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8765); parser.add_argument('--data-dir'); args=parser.parse_args()
    app=App(args.data_dir); server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler); server.app=app
    print(f'RupeeResolve sandbox: http://127.0.0.1:{server.server_port}',flush=True)
    print('Enforcement: '+('LOCAL DEVELOPMENT GUARD — real AgntID deferred' if app.gateway.mode=='local' else f'AgntID runtime at {app.gateway.url} (tool prefix {app.gateway.prefix!r}, fail-closed)'),flush=True)
    for role in ('operator','reviewer-one','reviewer-two'): print(role+' login token: '+app.auth.keys[role],flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=='__main__': main()
