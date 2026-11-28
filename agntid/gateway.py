import json, urllib.request, urllib.error, os
from .tools import Denied

class Gateway:
    def __init__(self,tools,mode='local',url=None,token=None,prefix=''):
        if mode not in ('local','agntid'): raise ValueError('Invalid gateway mode')
        if mode=='agntid' and not url: raise ValueError('AgntID URL required; no direct fallback')
        self.tools,self.mode,self.url,self.token,self.prefix=tools,mode,url,token,prefix
        self.sequence=0
        self.sessions={}
        self.tasks={}
        self.capability=None
    def _ensure_session(self,context):
        key=(context.case_id,context.agent)
        if key not in self.sessions:
            initialized=self.rpc(context,'initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'rupeeresolve-dispute-squad','version':'1.0'}})
            if initialized.get('protocolVersion')!='2025-06-18': raise Denied('Proxy negotiated unsupported MCP version')
            self.sessions.setdefault(key,'')
            self.notify(context,'notifications/initialized',{})
    def open_task(self,case_id,agent_id,user_id,prompt):
        if self.mode=='local': return None
        ctx=type('Ctx',(),{'case_id':case_id,'agent':agent_id})()
        self._ensure_session(ctx)
        task_id=f'task-{case_id}'
        result=self.rpc(ctx,'tools/call',{'name':'agntid_task_open','arguments':{'task_id':task_id,'agent_id':agent_id,'user_id':user_id,'prompt':prompt}})
        if result.get('isError'): raise Denied('AgntID task_open denied: '+str(result.get('content'))[:300])
        self.tasks[case_id]=task_id
        return result
    def close_task(self,case_id,agent_id='upi-master:v1'):
        if self.mode=='local': return None
        task_id=self.tasks.pop(case_id,None)
        if not task_id: return None
        ctx=type('Ctx',(),{'case_id':case_id,'agent':agent_id})()
        try:
            return self.rpc(ctx,'tools/call',{'name':'agntid_task_close','arguments':{'task_id':task_id}})
        except Denied:
            return None
    def rpc(self,context,method,params):
        self.sequence+=1
        body={'jsonrpc':'2.0','id':self.sequence,'method':method,'params':params}
        headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'}
        if self.token: headers['Authorization']='Bearer '+self.token
        # Deployment mapping must be verified with AgntID. These host-generated context
        # headers are a seam, not a claim that AgntID consumes/authenticates them.
        headers['X-Agntid-Case']=context.case_id; headers['X-Agntid-Agent']=context.agent
        if self.capability: headers['X-Upstream-Capability']=self.capability(context)
        key=(context.case_id,context.agent)
        if self.sessions.get(key): headers['Mcp-Session-Id']=self.sessions[key]
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url,data=json.dumps(body).encode(),headers=headers),timeout=15) as response:
                if response.headers.get('Mcp-Session-Id'): self.sessions[key]=response.headers['Mcp-Session-Id']
                raw=response.read(1_000_001)
                if len(raw)>1_000_000: raise Denied('Proxy response too large')
                if 'text/event-stream' in response.headers.get('Content-Type',''):
                    messages=[json.loads(line[5:].strip()) for line in raw.decode().splitlines() if line.startswith('data:')]
                    payload=next((m for m in messages if m.get('id')==body['id']),None)
                else: payload=json.loads(raw)
        except (OSError,ValueError,StopIteration) as exc: raise Denied('AgntID proxy unavailable or invalid; closed without local fallback') from exc
        if not payload or payload.get('id')!=body['id'] or 'error' in payload: raise Denied('AgntID proxy rejected request')
        return payload.get('result',{})
    def call(self,context,name,args):
        if self.mode=='local': return self.tools.call(context,name,args)
        # Never attribute a local-guard or transport denial to AgntID (AGENTS.md labeling rule).
        source='Gateway transport (fail-closed)'
        try:
            self._ensure_session(context)
            wire_args=dict(args)
            # Trusted identity travels as arguments (the AgntID runtime does not forward our headers upstream).
            # Always overwritten here, so a model proposal can never choose its own case or agent.
            wire_args['case_ref']=context.case_id; wire_args['calling_agent']=context.agent
            task_id=self.tasks.get(context.case_id)
            if task_id: wire_args['agntid_task_id']=task_id
            result=self.rpc(context,'tools/call',{'name':self.prefix+name,'arguments':wire_args})
            if result.get('isError'):
                text=str(result.get('content'))[:400]
                source='local development guard (upstream tool server)' if 'local development guard' in text else 'AgntID runtime (unverified attribution)'
                raise Denied('Upstream tool call denied: '+text)
            value=result.get('structuredContent')
            if value is None: value=json.loads(next(c['text'] for c in result['content'] if c['type']=='text'))
            corr=result.get('correlation_id') or (value.get('correlation_id') if isinstance(value,dict) else None)
            with self.tools.store.db(True) as db:
                self.tools.store.event(db,context.case_id,{'stage':context.agent,'tool':name,'arguments':args,'source':'AgntID runtime','allowed':True,'correlation_id':corr,'task_id':task_id})
            return value
        except Exception as exc:
            with self.tools.store.db(True) as db:
                self.tools.store.event(db,context.case_id,{'stage':context.agent,'tool':name,'source':source,'allowed':False,'reason':str(exc),'task_id':self.tasks.get(context.case_id)})
            raise Denied(str(exc)) from exc
    def notify(self,context,method,params):
        headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18','X-Agntid-Case':context.case_id,'X-Agntid-Agent':context.agent}
        if self.token: headers['Authorization']='Bearer '+self.token
        if self.capability: headers['X-Upstream-Capability']=self.capability(context)
        session=self.sessions.get((context.case_id,context.agent))
        if session: headers['Mcp-Session-Id']=session
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url,data=json.dumps({'jsonrpc':'2.0','method':method,'params':params}).encode(),headers=headers),timeout=15) as r: r.read(4096)
        except OSError as exc: raise Denied('Proxy initialization failed; no fallback') from exc
