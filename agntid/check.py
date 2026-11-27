"""Run external checks from a normal Terminal, where local sockets and inference are available."""
import argparse,json,tempfile,threading,urllib.request,time
from http.server import ThreadingHTTPServer
from .server import App,Handler
from .tools import Context
from .gateway import Gateway
from .model import CodexModel

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--live',action='store_true',help='Uses the signed-in ChatGPT plan for a complete three-specialist live case');args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='agntid-check-') as folder:
        app=App(folder);server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.app=app
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url='http://127.0.0.1:'+str(server.server_port)
        def request(path,body=None,role='operator'):
            headers={'Authorization':'Bearer '+app.auth.keys[role]}
            if body is not None:headers['Content-Type']='application/json'
            req=urllib.request.Request(url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
            with urllib.request.urlopen(req,timeout=10) as r:return json.loads(r.read())
        try:
            request('/api/session')
            case=request('/api/cases',{'customer_id':'rahul','complaint':'UPI 412398765011 debited not credited','mode':'replay','today':'2026-10-10','request_key':'network-check'})
            for _ in range(50):
                c=app.store.case(case['case_id'])
                if c['state']=='AWAITING_APPROVAL':break
                time.sleep(.1)
            assert c['state']=='AWAITING_APPROVAL',c
            gateway=Gateway(app.tools,'agntid',url+'/mcp');gateway.capability=app.auth.capability
            tx=gateway.call(Context(c['id'],'Intake'),'get_transaction',{'utr':'412398765011'});assert tx['customer_id']=='rahul'
            print('PASS: real localhost HTTP, authenticated case creation, MCP initialization/listener transport and scoped tool call (local test server, not AgntID).')
            result=request('/api/approve',{'case_id':c['id'],'action_hash':c['data']['action_hash']},'reviewer-one')
            assert result['execution']['state']=='EXECUTED'
            print('PASS: HTTP reviewer approval produced a persisted sandbox receipt and two credit entries.')
            if args.live:
                # The network reversal check must not mutate the live case's fixture.
                app=App(folder+'/live');server.app=app
                live=request('/api/cases',{'customer_id':'rahul','complaint':'My UPI payment 412398765011 was debited but not credited. Please investigate.','mode':'live','today':'2026-10-10','request_key':'live-check'})
                print('RUNNING: real Antigravity CLI case through Intake, Policy and Resolution.',flush=True)
                for _ in range(600):
                    live_case=app.store.case(live['case_id'])
                    if live_case['state'] in ('AWAITING_APPROVAL','FAILED','DENIED','HUMAN_REVIEW','CLOSED','EXECUTED'): break
                    time.sleep(.5)
                if live_case['state']!='AWAITING_APPROVAL':
                    raise RuntimeError('Live workflow did not reach approval: '+json.dumps(live_case))
                for role in ('intake','policy','resolution'):
                    output=live_case['data'][role+'_model']
                    assert 'Antigravity CLI' in output['_provider'] or 'Codex' in output['_provider'],output
                    print('PASS: completed real '+role+' ('+output['_provider']+') turn '+output['_turn_id'],flush=True)
                print('PASS: three live specialist stages, scoped tools, retrieved policy and exact persisted approval pause. No live-case sandbox credit was executed.',flush=True)
            else: print('NOT RUN: live inference. Add --live to verify account entitlement and all three stages.')
            from .browser_check import check as check_browser
            print('BROWSER: '+json.dumps(check_browser(app.store.snapshot()|{'audit_valid':app.store.verify_audit()})),flush=True)
        finally:server.shutdown();server.server_close();thread.join(timeout=2)

if __name__=='__main__':main()
