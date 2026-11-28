"""TEST DOUBLE ONLY, never shown as AgntID. A minimal stand-in for the AgntID runtime's MCP endpoint so the
AGNTID_GATEWAY=agntid path can be exercised without Docker. It mimics the public SDK contract (agntid-python):
  - agntid_task_open returns {"ok": true, "intent": {...}}; a reused task_id is rejected {"ok": false, "reason": "duplicate"}
  - every business call must carry a known, open agntid_task_id
  - tools are exposed with a prefix (default "upi_") and forwarded upstream with the static API key
  - our X-Agntid-* headers are NOT forwarded (the real runtime makes its own upstream request)
  - allowed results come back wrapped: {"__agntid_result": ..., "__agntid_policy_decision": {..., "correlation_id"}}
  - denials are isError results carrying __agntid_error + __agntid_policy_decision (reason, policy_name, correlation_id)
  - a simple access policy: principal_paise <= 1,000,000; request_reversal / request_fraud_hold only for calling_agent=Resolution
  - optional review pause for chosen tools (review_tools), bound to the task and exact arguments, approved via approve_all()
"""
import itertools, json, threading, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

SOURCE = 'fake AgntID runtime (test double)'


class FakeRuntime:
    def __init__(self, upstream_url, api_key, prefix='upi_', principal_cap=1_000_000, review_tools=(), shield=False):
        self.upstream_url, self.api_key, self.prefix, self.cap = upstream_url, api_key, prefix, principal_cap
        self.tasks, self.closed, self.log = {}, set(), []
        self.delegations = {}   # delegation_id -> tool allowlist
        self.review_tools, self.reviews = set(review_tools), {}
        self.shield = shield   # mimic the intent output shield: release approved facts, never the raw output
        self._corr = itertools.count(1)

    def corr(self):
        return f'fake-corr-{next(self._corr)}'

    def approve_all(self):
        for review in self.reviews.values():
            review['status'] = 'approved'

    def upstream(self, method, params, rpc_id=1):
        body = json.dumps({'jsonrpc': '2.0', 'id': rpc_id, 'method': method, 'params': params}).encode()
        host = self.upstream_url.split('/')[2]
        req = urllib.request.Request(self.upstream_url, data=body, headers={
            'Content-Type': 'application/json', 'Accept': 'application/json', 'MCP-Protocol-Version': '2025-06-18',
            'Authorization': 'Bearer ' + self.api_key, 'Host': host})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def handle(self, body):
        method, params, rpc_id = body.get('method'), body.get('params') or {}, body.get('id')
        ok = lambda result: {'jsonrpc': '2.0', 'id': rpc_id, 'result': result}
        result_of = lambda payload: ok({'content': [{'type': 'text', 'text': json.dumps(payload)}], 'structuredContent': payload, 'isError': False})

        def deny(reason, policy='fake-access-policy', review=None):
            decision = {'allowed': False, 'reason': reason, 'policy_name': policy, 'correlation_id': self.corr()}
            if review:
                decision['intent_validation'] = {'verdict': 'review_required', 'verdict_reason': reason, 'review': review}
            payload = {'__agntid_error': reason, '__agntid_policy_decision': decision, 'test_double': SOURCE}
            return ok({'content': [{'type': 'text', 'text': json.dumps(payload)}], 'isError': True})

        if method == 'initialize':
            return ok({'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'fake-agntid', 'version': '0'}})
        if method == 'tools/list':
            tools = self.upstream('tools/list', {})['result']['tools']
            return ok({'tools': [dict(t, name=self.prefix + t['name']) for t in tools]})
        if method != 'tools/call':
            return {'jsonrpc': '2.0', 'id': rpc_id, 'error': {'code': -32601, 'message': 'unknown'}}
        name, args = params.get('name', ''), dict(params.get('arguments') or {})
        if name == 'agntid_task_open':
            if args['task_id'] in self.tasks or args['task_id'] in self.closed:
                return result_of({'ok': False, 'reason': 'duplicate'})
            self.tasks[args['task_id']] = args
            return result_of({'ok': True, 'intent': {'prepared': False, 'reason': 'test double: no intent engine'}})
        if name == 'agntid_task_close':
            if self.tasks.pop(args.get('task_id'), None) is not None:
                self.closed.add(args.get('task_id'))
            return result_of({'ok': True})
        if name == 'agntid_delegation_open':
            if args.get('task_id') not in self.tasks:
                return result_of({'ok': False, 'reason': 'unknown task'})
            self.delegations[args['delegation_id']] = set(args.get('tool_allowlist') or [])
            return result_of({'ok': True})
        if name == 'agntid_delegation_close':
            self.delegations.pop(args.get('delegation_id'), None)
            return result_of({'ok': True})
        task = args.pop('agntid_task_id', None)
        delegation = args.pop('agntid_delegation_id', None)
        self.log.append((name, args.get('calling_agent'), task))
        if task not in self.tasks:
            return deny('No open task for this call', policy='task-context')
        if not name.startswith(self.prefix):
            return deny('Unknown tool', policy='catalog')
        if delegation is not None and name not in self.delegations.get(delegation, set()):
            return deny('Delegation tool allowlist: ' + name + ' is not delegated to this agent', policy='delegation')
        tool = name[len(self.prefix):]
        if tool in ('request_reversal', 'request_fraud_hold') and args.get('calling_agent') != 'Resolution':
            return deny('Access policy: only Resolution may call ' + tool)
        if isinstance(args.get('principal_paise'), int) and args['principal_paise'] > self.cap:
            return deny('Access policy: principal_paise above cap')
        if name in self.review_tools:
            key = (task, name, json.dumps(args, sort_keys=True))
            review = self.reviews.setdefault(key, {'review_id': f'rev-{len(self.reviews) + 1}', 'status': 'pending'})
            if review['status'] != 'approved':
                return deny('Review required: high-impact action', policy='review-required',
                            review={'review_id': review['review_id'], 'status': 'pending', 'outcome': 'review_required'})
        upstream = self.upstream('tools/call', {'name': tool, 'arguments': args}, rpc_id)
        result = upstream.get('result') or {}
        if result.get('isError'):
            return upstream   # upstream (local backstop) denial passes through unchanged
        corr = self.corr()
        output = result.get('structuredContent')
        flow = {'correlation_id': corr, 'steps': [{'step': 'intent_parsing', 'status': 'passed', 'details': {'confidence': 1, 'verdict_code': 'DECISION_CALL_allow'}}]}
        if self.shield:
            facts = [f'{k}: {v}' for k, v in sorted((output or {}).items())][:4]
            flow['steps'].append({'step': 'intent_output_shield', 'status': 'passed', 'details': {'raw_output_released': False, 'breach_detected': False, 'approved_facts': facts}})
            output = {'answer': 'Shielded summary (test double).', 'approved_facts': facts, 'completed_task_ids': ['t1'], 'pending_task_ids': []}
        wrapped = {'__agntid_result': output, '__agntid_execution_flow': flow,
                   '__agntid_policy_decision': {'allowed': True, 'correlation_id': corr}}
        return ok({'content': [{'type': 'text', 'text': json.dumps(wrapped)}], 'isError': False})


def serve(runtime, port=0):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0'))))
            if 'id' not in body:
                self.send_response(202); self.send_header('Content-Length', '0'); self.end_headers(); return
            out = json.dumps(runtime.handle(body)).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(out)))
            self.end_headers(); self.wfile.write(out)
    server = ThreadingHTTPServer(('127.0.0.1', port), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
