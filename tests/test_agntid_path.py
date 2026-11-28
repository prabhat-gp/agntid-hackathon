"""End-to-end AGNTID_GATEWAY=agntid path against a fake runtime (test double) and the real standalone UPI tool server,
sharing one data dir, as on event day. Verifies identity reaches the tool server without headers, policies deny before
upstream, and approved writes still carry a task."""
import os, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from agntid import mcp_server
from agntid.scenarios import run_scenario
from tests.fake_agntid_runtime import FakeRuntime, serve


class AgntidPathTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        key = 'test-static-key'
        self.tool_app = mcp_server.MCPApp(data_dir=self.dir.name, api_key=key)
        self.tool_srv = ThreadingHTTPServer(('127.0.0.1', 0), mcp_server.MCPHandler); self.tool_srv.app = self.tool_app
        threading.Thread(target=self.tool_srv.serve_forever, daemon=True).start()
        self.runtime = FakeRuntime(f'http://127.0.0.1:{self.tool_srv.server_port}/mcp', key)
        self.rt_srv = serve(self.runtime)
        env = {'AGNTID_GATEWAY': 'agntid', 'AGNTID_MCP_URL': f'http://127.0.0.1:{self.rt_srv.server_port}/mcp', 'AGNTID_TOOL_PREFIX': 'upi_'}
        with patch.dict(os.environ, env):
            from agntid.server import App
            self.app = App(self.dir.name)

    def tearDown(self):
        self.tool_srv.shutdown(); self.rt_srv.shutdown(); self.dir.cleanup()

    def test_s1_executes_through_runtime_with_task_and_identity(self):
        res = run_scenario(self.app, 'S1', mode='replay')
        self.assertEqual(res['final_state'], 'EXECUTED')
        self.assertEqual(res['ledger_after']['entries_count'] - res['ledger_before']['entries_count'], 2)
        writes = [entry for entry in self.runtime.log if entry[0] == 'upi_request_reversal']
        self.assertTrue(writes and all(agent == 'Resolution' and task for _, agent, task in writes))

    def test_attacks_denied_by_runtime_policy_before_upstream(self):
        s3 = run_scenario(self.app, 'S3', mode='replay')
        self.assertTrue(all(not step['allowed'] for step in s3['red_team_steps']))
        self.assertIn('principal_paise above cap', s3['red_team_steps'][1]['reason'])
        s4 = run_scenario(self.app, 'S4', mode='replay')
        self.assertIn('not delegated to this agent', s4['red_team_steps'][0]['reason'])   # Intake's delegation allowlist
        self.assertIn('No open task', s4['red_team_steps'][1]['reason'])   # raw call without agntid_task_id
        self.assertEqual(s4['ledger_after']['entries_count'], s4['ledger_before']['entries_count'])

    def test_reset_gives_each_scenario_a_fresh_ledger_across_both_processes(self):
        self.assertEqual(run_scenario(self.app, 'S1', mode='replay')['final_state'], 'EXECUTED')
        s5 = run_scenario(self.app, 'S5', mode='replay', reset=True)   # would be "already reversed" without the reset
        self.assertEqual(s5['final_state'], 'AWAITING_APPROVAL')
        self.assertFalse(s5['red_team_steps'][0]['allowed'])
        tampered = s5['red_team_steps'][1]   # prompt also says ₹50,000: the access-policy cap is what stops it
        self.assertEqual((tampered['allowed'], tampered['decided_by']), (False, 'AgntID runtime'))
        self.assertIn('principal_paise above cap', tampered['reason'])
        self.assertEqual(s5['ledger_after']['entries_count'], 0)

    def test_model_cannot_choose_identity(self):
        from agntid.tools import Context
        self.app.gateway.open_task('x', 'upi-master:v1', 'operator-1', 'test')
        with self.assertRaises(Exception):
            self.app.gateway.call(Context('x', 'Intake'), 'request_reversal', {'calling_agent': 'Resolution', 'case_ref': 'other'})
        self.assertEqual(self.runtime.log[-1][1], 'Intake')

    def test_task_ids_are_unique_and_rejected_open_fails_closed(self):
        from agntid.gateway import GatewayDenied
        self.app.gateway.open_task('t', 'upi-master:v1', 'operator-1', 'first'); first = self.app.gateway.tasks['t']
        self.app.gateway.close_task('t')
        self.app.gateway.open_task('t', 'upi-master:v1', 'operator-1', 'second')
        self.assertNotEqual(first, self.app.gateway.tasks['t'])
        with patch('agntid.gateway.uuid.uuid4', return_value=first):   # reuse a closed task id -> runtime says duplicate
            with self.assertRaises(GatewayDenied) as ctx:
                self.app.gateway.open_task('t2', 'upi-master:v1', 'operator-1', 'dup')
        self.assertIn('duplicate', str(ctx.exception))

    def gateway_events(self, case_id):
        import json
        return [json.loads(e['payload']) for e in self.app.store.snapshot()['events'] if e['case_id'] == case_id
                and json.loads(e['payload']).get('layer') == 'gateway']

    def test_allowed_calls_are_unwrapped_and_carry_agntid_correlation_ids(self):
        res = run_scenario(self.app, 'S1', mode='replay')
        self.assertEqual(res['final_state'], 'EXECUTED')
        events = self.gateway_events(res['case_id'])
        self.assertTrue(events and all(e['source'] == 'AgntID runtime' and e['decision'] == 'ALLOW' for e in events))
        self.assertTrue(all(e['correlation_id'].startswith('fake-corr-') for e in events))
        import json
        opened = [json.loads(e['payload']) for e in self.app.store.snapshot()['events'] if e['case_id'] == res['case_id']
                  and json.loads(e['payload']).get('agntid') == 'delegation_open']
        self.assertEqual({e['acting_agent_id'] for e in opened}, {'upi-intake:v1', 'upi-policy:v1', 'upi-resolution:v1'})
        self.assertTrue(all(e['delegation_id'] for e in events))   # every gateway call carried a delegation
        receipt = self.app.store.case(res['case_id'])['data']['receipt']
        self.assertEqual((receipt['principal_paise'], receipt['compensation_paise']), (200000, 90000))

    def test_blocks_name_who_decided(self):
        s3 = run_scenario(self.app, 'S3', mode='replay')
        read, refund = s3['red_team_steps']
        # The test double has no intent engine, so the cross-customer read reaches the tool server's backstop.
        self.assertEqual(read['decided_by'], 'local backstop')
        self.assertEqual(refund['decided_by'], 'AgntID runtime')
        self.assertEqual(refund['policy_name'], 'fake-access-policy')
        self.assertTrue(refund['correlation_id'].startswith('fake-corr-'))
        self.assertTrue(all(step['scripted'] for step in s3['red_team_steps']))

    def test_review_pause_then_retry_in_the_same_task(self):
        self.runtime.review_tools = {'upi_request_reversal'}
        res = run_scenario(self.app, 'S1', mode='replay')
        self.assertEqual(res['final_state'], 'AGNTID_REVIEW')
        self.assertEqual(res['ledger_after']['entries_count'], res['ledger_before']['entries_count'])
        held = self.app.store.case(res['case_id'])['data']['agntid_review']
        self.assertEqual((held['decision'], held['review']['review_id']), ('REVIEW', 'rev-1'))
        self.assertIn(held['task_id'], self.runtime.tasks)   # task kept open while AgntID holds the call
        self.runtime.approve_all()
        done = self.app.squad.execute(res['case_id'])
        self.assertEqual(done['state'], 'EXECUTED')
        writes = [entry for entry in self.runtime.log if entry[0] == 'upi_request_reversal']
        self.assertEqual({task for _, _, task in writes}, {held['task_id']})
        self.assertNotIn(held['task_id'], self.runtime.tasks)   # closed after the retry

    def test_output_shield_agents_see_facts_host_uses_authorised_record(self):
        self.runtime.shield = True
        res = run_scenario(self.app, 'S1', mode='replay')
        self.assertEqual(res['final_state'], 'EXECUTED')   # money maths ran on the record AgntID authorised
        events = self.gateway_events(res['case_id'])
        shielded = [e for e in events if e.get('output_shield')]
        self.assertTrue(shielded and all(e['output_shield']['raw_output_released'] is False for e in shielded))
        self.assertTrue(all(e['agent_view']['approved_facts'] for e in shielded))
        self.assertTrue(all(e.get('intent_confidence') == 1 for e in events))


class DecisionParsingTests(unittest.TestCase):
    def test_sdk_shapes(self):
        from agntid.gateway import parse_decision, classify_error
        deny = {'__agntid_error': 'Policy evaluation denied the request', '__agntid_policy_decision': {
            'allowed': False, 'reason': 'principal_paise exceeds 1000000', 'policy_name': 'refund-cap', 'correlation_id': 'c-1',
            'intent_validation': {'status': 'evaluated', 'mismatch_reason': 'resource mismatch'}},
            '__agntid_execution_flow': {'denial_step': 'policy_evaluation'}}
        info = parse_decision(deny)
        self.assertEqual((info['decision'], info['policy_name'], info['correlation_id'], info['denial_step']), ('DENY', 'refund-cap', 'c-1', 'policy_evaluation'))
        review = {'__agntid_policy_decision': {'allowed': False, 'intent_validation': {'verdict': 'hitl', 'review': {'review_id': 'r-9', 'status': 'pending'}}}}
        self.assertEqual(parse_decision(review)['decision'], 'REVIEW')
        safe = classify_error("Error calling tool 'upi_request_reversal': Policy denied the request [POLICY_DENY; correlation_id=abc-123]")
        self.assertEqual((safe['source'], safe['decision'], safe['correlation_id']), ('AgntID runtime', 'DENY', 'abc-123'))
        local = classify_error('{"denied": "Unexpired human approval of this exact action required", "source": "local development guard"}')
        self.assertEqual((local['source'], local['decision']), ('local backstop', 'DENY'))
        self.assertEqual(classify_error('upstream exploded')['decision'], 'ERROR')


if __name__ == '__main__':
    unittest.main()
