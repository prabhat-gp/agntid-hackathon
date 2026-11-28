"""Every agent tool call goes through this gateway.

local  : in-process typed tools (the local development guard; never presented as AgntID).
agntid : MCP Streamable HTTP to the AgntID runtime, which applies its protection profile, access policies, intent check
         and review pause, then calls the UPI tool server. Fail closed: once configured there is no local fallback.

Decision metadata follows the public AgntID SDK contract (github.com/AGNTID-AI/agntid-python: decision.py, denial.py,
mcp_wrapper.py, task.py): `__agntid_result` wraps an allowed tool's output; `__agntid_policy_decision`,
`__agntid_execution_flow` and `__agntid_error` carry the outcome, correlation ID, intent verdict and review state.
"""
import itertools, json, os, re, threading, urllib.error, urllib.request, uuid
from .tools import Denied, READS

AGNTID = 'AgntID runtime'
LOCAL = 'local backstop'
TRANSPORT = 'gateway transport (fail-closed)'
LOCAL_MARKER = 'local development guard'   # written by our tool server on its own (backstop) denials
PROTOCOL_VERSION = '2025-06-18'
MASTER_AGENT = 'upi-master:v1'


class GatewayDenied(Denied):
    """A refused tool call with structured decision info: source (who decided), decision, reason, correlation ID."""
    def __init__(self, message, info=None):
        super().__init__(message)
        self.info = dict(info or {})


class ReviewRequired(GatewayDenied):
    """AgntID paused the call for human review. Not a block: retry after the reviewer approves it in AgntID."""


class _SessionExpired(Exception):
    pass


class _Ctx:
    def __init__(self, case_id, agent):
        self.case_id, self.agent = case_id, agent


_SAFE_ERROR = re.compile(
    r"(?P<message>(?:Policy|Intent|Execution|Tool)[^\"{}\[\]\n]{1,200}?)\s*"
    r"\[(?P<code>[A-Z][A-Z0-9_]*);\s*correlation_id=(?P<correlation_id>[A-Za-z0-9_.:-]+)\]")
_REVIEW_WORDS = ('review required', 'review_required', 'waiting for agntid', 'pending review', 'awaiting review')


def _json_in(text):
    """First JSON object in a string (pure JSON, or prefixed like "Error calling tool 'x': {...}")."""
    if not isinstance(text, str):
        return None
    decoder = json.JSONDecoder()
    for candidate in (text.strip(), text[text.find('{'):] if '{' in text else ''):
        if not candidate:
            continue
        try:
            value, _ = decoder.raw_decode(candidate)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _strip(value):
    """Remove platform fields (__agntid_*) recursively, as the SDK does before handing results to the agent."""
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if not (isinstance(k, str) and k.startswith('__agntid_'))}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def _outcome(value):
    value = str(value or '').lower()
    if value in ('hitl', 'review', 'review_required'):
        return 'REVIEW'
    return {'allow': 'ALLOW', 'deny': 'DENY'}.get(value)


def parse_decision(payload, default=None):
    """Flatten AgntID decision metadata found in one payload; None when it carries none."""
    if not isinstance(payload, dict):
        return None
    policy, flow, err = payload.get('__agntid_policy_decision'), payload.get('__agntid_execution_flow'), payload.get('__agntid_error')
    if not isinstance(policy, dict) and not isinstance(flow, dict) and not err:
        return None
    policy = policy if isinstance(policy, dict) else {}
    flow = flow if isinstance(flow, dict) else {}
    intent = policy.get('intent_validation') if isinstance(policy.get('intent_validation'), dict) else {}
    review = intent.get('review') if isinstance(intent.get('review'), dict) else flow.get('review') if isinstance(flow.get('review'), dict) else None
    outcome = (_outcome(review.get('outcome')) if review else None) or _outcome(intent.get('verdict'))
    if review and not outcome and str(review.get('status') or 'pending') == 'pending':
        outcome = 'REVIEW'
    if not outcome:
        outcome = ('ALLOW' if policy.get('allowed') else 'DENY') if 'allowed' in policy else ('DENY' if err else default)
    err_text = err if isinstance(err, str) else (json.dumps(err) if err else '')
    info = {
        'source': AGNTID, 'decision': outcome,
        'reason': str(intent.get('verdict_reason') or policy.get('reason') or err_text or ''),
        'policy_name': str(policy.get('policy_name') or ''),
        'correlation_id': str(policy.get('correlation_id') or flow.get('correlation_id') or (review or {}).get('operation_id') or ''),
        'verdict_code': str(intent.get('verdict_code') or ''),
        'intent_status': str(intent.get('status') or ''),
        'intent_mismatch': str(intent.get('mismatch_reason') or ''),
        'denial_step': str(flow.get('denial_step') or ''),
    }
    if review:
        info['review'] = {k: review[k] for k in ('review_id', 'status', 'outcome', 'expires_at', 'arguments_digest', 'approver_id', 'approval_source') if review.get(k)}
    safe = _SAFE_ERROR.search(err_text) if err_text else None
    if safe:
        info['correlation_id'] = info['correlation_id'] or safe.group('correlation_id')
        info['verdict_code'] = info['verdict_code'] or safe.group('code')
        if info['reason'] == err_text:
            info['reason'] = safe.group('message').strip()
    return {k: v for k, v in info.items() if v not in ('', None)}


def _payloads(result):
    """Candidate dict payloads of an MCP CallToolResult: structuredContent, JSON text blocks, and their 'result'."""
    if not isinstance(result, dict):
        return []
    out = []
    if isinstance(result.get('structuredContent'), dict):
        out.append(result['structuredContent'])
    for block in result.get('content') or []:
        if isinstance(block, dict) and block.get('type') == 'text':
            value = _json_in(block.get('text'))
            if value is not None:
                out.append(value)
    for value in list(out):
        if isinstance(value.get('result'), dict):
            out.append(value['result'])
    return out


def _text(result):
    return ' '.join(str(b.get('text', '')) for b in (result.get('content') or []) if isinstance(b, dict))[:4000]


def _decision_from_text(text):
    payload = _json_in(text)
    info = parse_decision(payload, default='DENY') if payload else None
    if info:
        return info
    safe = _SAFE_ERROR.search(text or '')
    if safe:
        return {'source': AGNTID, 'decision': 'DENY', 'reason': safe.group('message').strip(),
                'verdict_code': safe.group('code'), 'correlation_id': safe.group('correlation_id')}
    return None


def classify_error(text):
    """Who refused an error result, and how. The upstream local guard is never attributed to AgntID."""
    text = text or ''
    if LOCAL_MARKER in text:
        payload = _json_in(text) or {}
        inner = payload.get('__agntid_result') if isinstance(payload.get('__agntid_result'), dict) else payload
        # The call reached our tool server, so AgntID allowed it; its correlation ID (if any) is kept for the record.
        info = {'source': LOCAL, 'decision': 'DENY', 'reason': str(inner.get('denied') or text)[:400]}
        agntid = parse_decision(payload)
        if agntid and agntid.get('correlation_id'):
            info['correlation_id'] = agntid['correlation_id']
        return info
    lowered = text.lower()
    if 'delegation does not authorize' in lowered:
        return {'source': AGNTID, 'decision': 'DENY', 'denial_step': 'delegation',
                'reason': 'Not in this agent\'s AgntID delegation: ' + text[text.lower().find('delegation does not'):][:200]}
    if re.search(r'unknown tool|no such tool|tool not found', lowered):
        # The runtime only exposes tools inside its current tool scope (reviewed + allowed by the protection profile).
        return {'source': AGNTID, 'decision': 'DENY', 'denial_step': 'tool_scope',
                'reason': 'Tool not exposed by AgntID (outside the runtime tool scope, e.g. held for review): ' + text[:200]}
    info = _decision_from_text(text)
    payload = _json_in(text)
    if info and isinstance(payload, dict):
        info.update({k: v for k, v in flow_summary(payload.get('__agntid_execution_flow')).items() if k not in info})
    if info:
        if info.get('decision') != 'REVIEW' and any(w in lowered for w in _REVIEW_WORDS):
            info['decision'] = 'REVIEW'
        return info
    if any(w in lowered for w in _REVIEW_WORDS):
        return {'source': AGNTID, 'decision': 'REVIEW', 'reason': text[:400]}
    return {'source': AGNTID, 'decision': 'ERROR', 'reason': (text or 'Error result without AgntID decision metadata')[:400]}


def flow_summary(flow):
    """Intent confidence and output-shield evidence from __agntid_execution_flow (kept for the UI and the record)."""
    out = {}
    if not isinstance(flow, dict):
        return out
    if flow.get('correlation_id'):
        out['correlation_id'] = str(flow['correlation_id'])
    for step in flow.get('steps') or []:
        details = step.get('details') if isinstance(step.get('details'), dict) else {}
        if step.get('step') == 'intent_parsing' and 'confidence' in details:
            out['intent_confidence'] = details.get('confidence')
            out['intent_verdict'] = details.get('verdict_code') or details.get('verdict')
        if step.get('step') == 'intent_output_shield':
            out['output_shield'] = {k: details.get(k) for k in ('raw_output_released', 'breach_detected', 'approved_facts', 'directives', 'model')
                                    if details.get(k) is not None}
    out['steps'] = [f"{s.get('step')}:{s.get('status')}" for s in flow.get('steps') or [] if isinstance(s, dict)]
    return out


def describe(info):
    """One-line human message for a refused call, naming who decided."""
    reason = info.get('reason') or 'no reason given'
    extra = ''.join(f' · {label} {info[key]}' for key, label in (('policy_name', 'policy'), ('intent_mismatch', 'intent:'), ('correlation_id', 'correlation'))
                    if info.get(key))
    if info.get('source') == LOCAL:
        return f'Local backstop blocked: {reason}{extra}'
    if info.get('source') == TRANSPORT:
        return f'Gateway transport error (fail-closed, no local fallback): {reason}'
    if info.get('decision') == 'REVIEW':
        return f'AgntID: waiting for review — {reason}{extra}'
    if info.get('decision') == 'ERROR':
        return f'AgntID runtime error: {reason}{extra}'
    return f'AgntID blocked: {reason}{extra}'


class Gateway:
    def __init__(self, tools, mode='local', url=None, token=None, prefix='', timeout=None):
        if mode not in ('local', 'agntid'):
            raise ValueError('Invalid gateway mode')
        if mode == 'agntid' and not url:
            raise ValueError('AgntID URL required; no direct fallback')
        self.tools, self.mode, self.url, self.token, self.prefix = tools, mode, url, token, prefix
        self.timeout = float(timeout or os.environ.get('AGNTID_RPC_TIMEOUT') or 90)
        self.protocol_version = PROTOCOL_VERSION
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self.sessions = {}   # case_id -> Mcp-Session-Id: one MCP session per case, like one SDK client per run
        self.tasks = {}      # case_id -> open AgntID task_id
        self.delegations = {}   # case_id -> open AgntID delegation_id (the specialist currently acting)
        self.capability = None

    # ---- events -------------------------------------------------------------------------------------------------
    def _event(self, case_id, payload):
        with self.tools.store.db(True) as db:
            self.tools.store.event(db, case_id, payload)

    # ---- MCP transport --------------------------------------------------------------------------------------------
    def _headers(self, context):
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                   'MCP-Protocol-Version': self.protocol_version}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        # Host-generated context headers. The AgntID runtime makes its own upstream request and does not forward them;
        # trusted identity reaches the tool server as gateway-written arguments instead (see call()).
        headers['X-Agntid-Case'] = context.case_id
        headers['X-Agntid-Agent'] = context.agent
        if self.capability:
            headers['X-Upstream-Capability'] = self.capability(context)
        session = self.sessions.get(context.case_id)
        if session:
            headers['Mcp-Session-Id'] = session
        return headers

    @staticmethod
    def _parse(raw, content_type, rid):
        head = raw.lstrip()[:6]
        if 'text/event-stream' in content_type or head.startswith((b'event:', b'data:')):
            for line in raw.decode('utf-8', 'replace').splitlines():
                if line.startswith('data:') and line[5:].strip():
                    message = json.loads(line[5:].strip())
                    if isinstance(message, dict) and message.get('id') == rid:
                        return message
            return None
        return json.loads(raw) if raw.strip() else None

    def rpc(self, context, method, params):
        with self._lock:
            rid = next(self._ids)
        body = {'jsonrpc': '2.0', 'id': rid, 'method': method, 'params': params}
        headers = self._headers(context)
        sent_session = 'Mcp-Session-Id' in headers
        try:
            request = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=headers)
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.headers.get('Mcp-Session-Id'):
                    self.sessions[context.case_id] = response.headers['Mcp-Session-Id']
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise GatewayDenied('AgntID response too large', {'source': TRANSPORT, 'decision': 'ERROR', 'reason': 'response too large'})
                payload = self._parse(raw, response.headers.get('Content-Type', ''), rid)
        except urllib.error.HTTPError as exc:
            detail = exc.read(800).decode('utf-8', 'replace') if exc.fp else ''
            if exc.code == 404 and sent_session:
                self.sessions.pop(context.case_id, None)
                raise _SessionExpired() from exc
            info = _decision_from_text(detail) or {'source': TRANSPORT, 'decision': 'ERROR'}
            info.setdefault('reason', f'HTTP {exc.code} from the AgntID runtime: {detail[:300]}')
            raise GatewayDenied(describe(info), info) from exc
        except (OSError, ValueError) as exc:
            info = {'source': TRANSPORT, 'decision': 'ERROR', 'reason': f'AgntID runtime unreachable or invalid response ({exc})'[:400]}
            raise GatewayDenied(describe(info), info) from exc
        if not isinstance(payload, dict) or payload.get('id') != rid:
            info = {'source': TRANSPORT, 'decision': 'ERROR', 'reason': 'No matching JSON-RPC response from the AgntID runtime'}
            raise GatewayDenied(describe(info), info)
        if 'error' in payload:
            err = payload['error'] if isinstance(payload['error'], dict) else {'message': str(payload['error'])}
            text = str(err.get('message', '')) + (' ' + json.dumps(err['data']) if err.get('data') is not None else '')
            info = (parse_decision(err.get('data'), default='DENY') if isinstance(err.get('data'), dict) else None) or classify_error(text)
            raise (ReviewRequired if info.get('decision') == 'REVIEW' else GatewayDenied)(describe(info), info)
        return payload.get('result', {})

    def notify(self, context, method, params):
        headers = self._headers(context)
        body = json.dumps({'jsonrpc': '2.0', 'method': method, 'params': params}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url, data=body, headers=headers), timeout=self.timeout) as response:
                response.read(4096)
        except OSError as exc:
            info = {'source': TRANSPORT, 'decision': 'ERROR', 'reason': f'MCP initialization failed ({exc})'[:400]}
            raise GatewayDenied(describe(info), info) from exc

    def _ensure_session(self, context):
        key = context.case_id
        if key in self.sessions:
            return
        init = self.rpc(context, 'initialize', {'protocolVersion': PROTOCOL_VERSION, 'capabilities': {},
                                                'clientInfo': {'name': 'rupeeresolve-dispute-squad', 'version': '1.1'}})
        negotiated = init.get('protocolVersion') if isinstance(init, dict) else None
        if not isinstance(negotiated, str) or not negotiated:
            info = {'source': TRANSPORT, 'decision': 'ERROR', 'reason': 'AgntID runtime did not negotiate an MCP protocol version'}
            raise GatewayDenied(describe(info), info)
        self.protocol_version = negotiated
        self.sessions.setdefault(key, '')
        self.notify(context, 'notifications/initialized', {})

    def _request(self, context, method, params):
        self._ensure_session(context)
        try:
            return self.rpc(context, method, params)
        except _SessionExpired:
            self._ensure_session(context)   # runtime restarted or session timed out: start a fresh MCP session once
            return self.rpc(context, method, params)

    # ---- AgntID task lifecycle -------------------------------------------------------------------------------------
    def open_task(self, case_id, agent_id, user_id, prompt):
        """agntid_task_open with trusted identity and prompt from application code (never model output)."""
        if self.mode == 'local':
            return None
        task_id = str(uuid.uuid4())   # opaque and never reused: the runtime rejects duplicate task IDs
        result = self._request(_Ctx(case_id, agent_id), 'tools/call', {'name': 'agntid_task_open', 'arguments': {
            'task_id': task_id, 'agent_id': agent_id, 'user_id': user_id, 'prompt': prompt}})
        payload = next((p for p in _payloads(result) if 'ok' in p), None) or {}
        ok = payload.get('ok') is True and not result.get('isError')
        intent = payload.get('intent') if isinstance(payload.get('intent'), dict) else {}
        snapshot = intent.get('snapshot') if isinstance(intent.get('snapshot'), dict) else {}
        record = {'stage': 'Master', 'agntid': 'task_open', 'task_id': task_id, 'agent_id': agent_id, 'ok': ok, 'source': AGNTID,
                  'intent_prepared': intent.get('prepared'), 'intent_reason': intent.get('reason'),
                  'eligible_tool_count': intent.get('eligible_tool_count'), 'relevant_tool_count': intent.get('relevant_tool_count'),
                  'relevant_tools': snapshot.get('relevant_tool_names') or snapshot.get('relevant_tool_ids') or None,
                  'intent_engine': snapshot.get('engine_id')}
        if not ok:
            record['reason'] = str(payload.get('reason') or _text(result) or 'task open rejected')[:400]
        self._event(case_id, {k: v for k, v in record.items() if v is not None})
        if not ok:
            info = {'source': AGNTID, 'decision': 'DENY', 'reason': 'task_open rejected: ' + record['reason']}
            raise GatewayDenied(describe(info), info)
        self.tasks[case_id] = task_id
        return payload

    def close_task(self, case_id, agent_id=MASTER_AGENT):
        if self.mode == 'local':
            return None
        if self.delegations.get(case_id):
            self.close_delegation(case_id)
        task_id = self.tasks.pop(case_id, None)
        if not task_id:
            return None
        try:
            result = self._request(_Ctx(case_id, agent_id), 'tools/call', {'name': 'agntid_task_close', 'arguments': {'task_id': task_id}})
            self._event(case_id, {'stage': 'Master', 'agntid': 'task_close', 'task_id': task_id, 'source': AGNTID})
            return result
        except Denied:
            return None

    def list_tools(self, case_id):
        """tools/list through the AgntID runtime: what agents can currently see (local mode: our own catalog)."""
        if self.mode == 'local':
            from .tools import specs
            return specs()
        result = self._request(_Ctx(case_id, MASTER_AGENT), 'tools/list', {})
        return result.get('tools', []) if isinstance(result, dict) else []

    # ---- AgntID delegation (master -> specialist) -------------------------------------------------------------
    AGENT_IDS = {'Intake': 'upi-intake:v1', 'Policy': 'upi-policy:v1', 'Resolution': 'upi-resolution:v1'}

    def open_delegation(self, case_id, role, intent_text, tools, resource=''):
        """agntid_delegation_open: the master hands one specialist a delegated intent and a tool allowlist inside the
        case's open task. Calls then carry agntid_delegation_id, so AgntID attributes them to that specialist."""
        if self.mode == 'local' or not self.tasks.get(case_id):
            return None
        task_id, delegation_id = self.tasks[case_id], str(uuid.uuid4())
        acting = self.AGENT_IDS.get(role, role)
        args = {'task_id': task_id, 'delegation_id': delegation_id, 'parent_delegation_id': '', 'parent_agent_id': MASTER_AGENT,
                'acting_agent_id': acting,
                'delegated_intent': {'text': intent_text, 'action': '', 'resource': resource, 'scope': {}, 'constraints': [], 'source': 'framework_delegation'},
                # The runtime matches allowlists by action id ("upi.get_transaction"); MCP names use the prefix ("upi_...").
                'tool_allowlist': sorted({f"{self.prefix.rstrip('_.')}.{t}" for t in tools} | {self.prefix + t for t in tools}), 'approval': {}}
        result = self._request(_Ctx(case_id, MASTER_AGENT), 'tools/call', {'name': 'agntid_delegation_open', 'arguments': args})
        payload = next((p for p in _payloads(result) if 'ok' in p), None) or {}
        ok = payload.get('ok') is True and not result.get('isError')
        record = {'stage': 'Master', 'agntid': 'delegation_open', 'delegation_id': delegation_id, 'task_id': task_id, 'acting_agent_id': acting,
                  'tool_allowlist': args['tool_allowlist'], 'ok': ok, 'source': AGNTID}
        if not ok:
            record['reason'] = str(payload.get('reason') or _text(result) or 'delegation open rejected')[:400]
        self._event(case_id, record)
        if not ok:
            info = {'source': AGNTID, 'decision': 'DENY', 'reason': 'delegation_open rejected: ' + record['reason']}
            raise GatewayDenied(describe(info), info)
        self.delegations[case_id] = delegation_id
        return delegation_id

    def close_delegation(self, case_id, status='completed'):
        if self.mode == 'local':
            return None
        delegation_id = self.delegations.pop(case_id, None)
        task_id = self.tasks.get(case_id)
        if not delegation_id or not task_id:
            return None
        try:
            self._request(_Ctx(case_id, MASTER_AGENT), 'tools/call', {'name': 'agntid_delegation_close', 'arguments': {
                'task_id': task_id, 'delegation_id': delegation_id, 'status': status, 'reason': None}})
            self._event(case_id, {'stage': 'Master', 'agntid': 'delegation_close', 'delegation_id': delegation_id, 'status': status, 'source': AGNTID})
        except Denied:
            pass
        return delegation_id

    def detach_task(self, case_id):
        """Stop tracking an open task without closing it (kept open while AgntID holds a call for review)."""
        return self.tasks.pop(case_id, None)

    def resume_task(self, case_id, task_id):
        self.tasks[case_id] = task_id

    # ---- tool calls -------------------------------------------------------------------------------------------------
    @staticmethod
    def _unwrap(result):
        payloads = _payloads(result)
        wrapped = next((p for p in payloads if '__agntid_result' in p), None)
        meta = wrapped if wrapped is not None else next((p for p in payloads if parse_decision(p)), None)
        info = (parse_decision(meta, default='ALLOW') if meta else None) or {}
        if wrapped is not None:
            value = wrapped['__agntid_result']
            if isinstance(value, str):
                value = _json_in(value) or value
        elif payloads:
            value = payloads[0]
        else:
            raise ValueError('Tool result carried no JSON payload')
        value = _strip(value)
        if isinstance(value, dict) and set(value) == {'result'} and isinstance(value['result'], dict):
            value = value['result']
        meta_block = result.get('_meta') if isinstance(result.get('_meta'), dict) else {}
        if meta_block.get('correlation_id') and not info.get('correlation_id'):
            info['correlation_id'] = str(meta_block['correlation_id'])
        info.update(source=AGNTID, decision='ALLOW')   # a returned result means the runtime let the call through
        info.pop('reason', None)
        flow = (wrapped or meta or {}).get('__agntid_execution_flow') if isinstance(wrapped or meta, dict) else None
        info.update(flow_summary(flow))
        return value, info

    def call(self, context, name, args, host_record=False):
        """Route one tool call through AgntID. With host_record=True (trusted host orchestration only, never model
        proposals), a READ that AgntID allowed is followed by a local read of that same authorised record, because AgntID's
        output shield releases only approved facts to agents while the deterministic money maths needs structured fields."""
        if self.mode == 'local':
            return self.tools.call(context, name, args)
        task_id = self.tasks.get(context.case_id)
        record = {'stage': context.agent, 'tool': name, 'arguments': args, 'task_id': task_id, 'layer': 'gateway'}
        try:
            if not isinstance(args, dict):
                info = {'source': LOCAL, 'decision': 'DENY', 'reason': 'Tool arguments must be a JSON object'}
                raise GatewayDenied(describe(info), info)
            wire_args = dict(args)
            # Trusted identity travels as arguments (the runtime does not forward our headers upstream). Always
            # overwritten here, so a model proposal can never choose its own case or agent.
            wire_args['case_ref'] = context.case_id
            wire_args['calling_agent'] = context.agent
            if task_id:
                wire_args['agntid_task_id'] = task_id
                if self.delegations.get(context.case_id):
                    wire_args['agntid_delegation_id'] = self.delegations[context.case_id]
                    record['delegation_id'] = self.delegations[context.case_id]
            result = self._request(context, 'tools/call', {'name': self.prefix + name, 'arguments': wire_args})
            if result.get('isError'):
                info = classify_error(_text(result))
                raise (ReviewRequired if info.get('decision') == 'REVIEW' else GatewayDenied)(describe(info), info)
            value, info = self._unwrap(result)
            self._event(context.case_id, record | info | {'allowed': True, 'agent_view': value if isinstance(value, dict) and 'approved_facts' in value else None})
            if host_record and name in READS and isinstance(value, dict) and 'approved_facts' in value:
                return self.tools.call(context, name, args)   # record AgntID just authorised; agents still saw only the facts
            return value
        except GatewayDenied as exc:
            info = {'source': TRANSPORT, 'decision': 'ERROR'} | exc.info
            self._event(context.case_id, record | info | {'allowed': False, 'reason': info.get('reason') or str(exc)})
            raise
        except Exception as exc:
            info = {'source': TRANSPORT, 'decision': 'ERROR', 'reason': f'Gateway error ({exc})'[:400]}
            self._event(context.case_id, record | info | {'allowed': False})
            raise GatewayDenied(describe(info), info) from exc
