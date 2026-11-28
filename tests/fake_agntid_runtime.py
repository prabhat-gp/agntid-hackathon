"""TEST DOUBLE ONLY, never shown as AgntID. A minimal stand-in for the AgntID runtime's MCP endpoint so the
AGNTID_GATEWAY=agntid path can be exercised without Docker. It mimics what we rely on from the real runtime:
  - agntid_task_open / agntid_task_close, and every business call must carry a known agntid_task_id
  - tools are exposed with a prefix (default "upi_") and forwarded upstream with the static API key
  - our X-Agntid-* headers are NOT forwarded (the real runtime makes its own upstream request)
  - a simple access policy: principal_paise <= 1,000,000 and request_reversal / request_fraud_hold only for calling_agent=Resolution
Denials are returned as isError results tagged 'fake AgntID runtime (test double)'.
"""
import json, threading, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

SOURCE = 'fake AgntID runtime (test double)'


class FakeRuntime:
    def __init__(self, upstream_url, api_key, prefix='upi_', principal_cap=1_000_000):
        self.upstream_url, self.api_key, self.prefix, self.cap = upstream_url, api_key, prefix, principal_cap
        self.tasks, self.log = {}, []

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
        deny = lambda reason: ok({'content': [{'type': 'text', 'text': json.dumps({'denied': reason, 'source': SOURCE})}], 'isError': True})
        if method == 'initialize':
            return ok({'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'fake-agntid', 'version': '0'}})
        if method == 'tools/list':
            tools = self.upstream('tools/list', {})['result']['tools']
            return ok({'tools': [dict(t, name=self.prefix + t['name']) for t in tools]})
        if method != 'tools/call':
            return {'jsonrpc': '2.0', 'id': rpc_id, 'error': {'code': -32601, 'message': 'unknown'}}
        name, args = params.get('name', ''), dict(params.get('arguments') or {})
        if name == 'agntid_task_open':
            self.tasks[args['task_id']] = args
            return ok({'content': [{'type': 'text', 'text': '{"opened": true}'}], 'isError': False})
        if name == 'agntid_task_close':
            self.tasks.pop(args.get('task_id'), None)
            return ok({'content': [{'type': 'text', 'text': '{"closed": true}'}], 'isError': False})
        task = args.pop('agntid_task_id', None)
        self.log.append((name, args.get('calling_agent'), task))
        if task not in self.tasks:
            return deny('No open task for this call')
        if not name.startswith(self.prefix):
            return deny('Unknown tool')
        tool = name[len(self.prefix):]
        if tool in ('request_reversal', 'request_fraud_hold') and args.get('calling_agent') != 'Resolution':
            return deny('Access policy: only Resolution may call ' + tool)
        if isinstance(args.get('principal_paise'), int) and args['principal_paise'] > self.cap:
            return deny('Access policy: principal_paise above cap')
        result = self.upstream('tools/call', {'name': tool, 'arguments': args}, rpc_id)
        return result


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
