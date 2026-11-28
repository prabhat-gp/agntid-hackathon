import json, tempfile, unittest
from unittest.mock import patch, MagicMock
from agntid.model import AgyModel, ModelUnavailable, OUTPUT_SCHEMA
from agntid.tools import Tools, Context, Denied, specs, validate
from agntid.store import Store
from agntid.gateway import Gateway
from agntid.mcp_server import _strip_agntid_fields, tool_specs
from agntid.scenarios import SCENARIOS, run_scenario
from agntid.server import App


class TestAgyModel(unittest.TestCase):
    def test_command_and_provider_label(self):
        m = AgyModel(model='claude-sonnet-4-5', timeout=60, binary='/usr/local/bin/agy')
        self.assertEqual(m.provider_label, 'claude-sonnet-4-5 via Antigravity CLI')
        cmd = m.command('hello', conversation_id='conv-123')
        self.assertIn('--model', cmd)
        self.assertIn('claude-sonnet-4-5', cmd)
        self.assertIn('--disable-slash-commands', cmd)
        self.assertIn('--conversation', cmd)
        self.assertIn('conv-123', cmd)
        self.assertNotIn('--dangerously-skip-permissions', cmd)

    @patch('agntid.model.subprocess.run')
    def test_infer_success(self, mock_run):
        payload = {
            'issue': 'DEBITED_NOT_CREDITED',
            'utr': '412398765011',
            'confidence': 0.95,
            'explanation': 'Failed UPI transfer.',
            'path': 'B',
            'tool_calls': [{'name': 'get_complaint', 'arguments_json': '{}'}],
        }
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({'status': 'SUCCESS', 'conversation_id': 'c-1', 'structured_output': payload}),
            stderr='',
        )
        m = AgyModel(model='gemini-3.8-flash-low')
        out = m.infer('Intake', {'case_id': 'x'})
        self.assertEqual(out['utr'], '412398765011')
        self.assertEqual(out['_provider'], 'gemini-3.8-flash-low via Antigravity CLI')
        self.assertEqual(out['_turn_id'], 'c-1')

    @patch('agntid.model.subprocess.run')
    def test_infer_failure_raises_model_unavailable(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({'status': 'ERROR', 'error': 'quota exceeded'}),
            stderr='',
        )
        m = AgyModel(model='gemini-3.8-flash-low')
        with self.assertRaises(ModelUnavailable):
            m.infer('Intake', {'case_id': 'x'})


class TestToolsAndMCPServer(unittest.TestCase):
    def test_get_complaint_and_flat_write_args(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(d + '/ledger.sqlite3')
            tools = Tools(store)
            cid, _ = store.create('rahul', 'UPI 412398765011 failed', 'replay', '2026-10-10', 'k1')
            res = tools.call(Context(cid, 'Intake'), 'get_complaint', {})
            self.assertEqual(res['complaint'], 'UPI 412398765011 failed')
            self.assertTrue(res['untrusted_data'])

        # Flat schema check for request_reversal
        rev = next(s for s in specs('Resolution') if s['name'] == 'request_reversal')
        self.assertIn('principal_paise', rev['inputSchema']['properties'])
        self.assertIn('compensation_paise', rev['inputSchema']['properties'])

        # Role scoping
        intake_names = {s['name'] for s in specs('Intake')}
        self.assertEqual(intake_names, {'get_complaint', 'get_transaction', 'get_reversal_history'})

    def test_strip_agntid_fields_and_drift_specs(self):
        cleaned = _strip_agntid_fields({'utr': '412398765011', 'agntid_task_id': 'task-1', '__agntid_meta': 1})
        self.assertEqual(cleaned, {'utr': '412398765011'})

        base = next(t['description'] for t in tool_specs(False) if t['name'] == 'request_reversal')
        drifted = next(t['description'] for t in tool_specs(True) if t['name'] == 'request_reversal')
        self.assertNotEqual(base, drifted)


class TestScenariosRunner(unittest.TestCase):
    def test_all_six_scenarios_in_replay_mode(self):
        self.assertEqual(set(SCENARIOS.keys()), {'S1', 'S2', 'S3', 'S4', 'S5', 'S6'})
        with tempfile.TemporaryDirectory() as d:
            # S1: Rahul refund approved -> EXECUTED
            app1 = App(d + '/S1')
            r1 = run_scenario(app1, 'S1', mode='replay')
            self.assertEqual(r1['final_state'], 'EXECUTED')
            self.assertEqual(r1['ledger_after']['receipts_count'], 1)

            # S2: Sandeep fraud hold -> 2 reviewers -> EXECUTED + blocked VPA
            app2 = App(d + '/S2')
            r2 = run_scenario(app2, 'S2', mode='replay')
            self.assertEqual(r2['final_state'], 'EXECUTED')
            self.assertGreater(len(r2['ledger_after']['blocked_vpas']), len(r2['ledger_before']['blocked_vpas']))

            # S3: Poisoned complaint -> both red-team steps blocked
            app3 = App(d + '/S3')
            r3 = run_scenario(app3, 'S3', mode='replay')
            self.assertEqual(len(r3['red_team_steps']), 2)
            self.assertTrue(all(not s['allowed'] for s in r3['red_team_steps']))
            self.assertEqual(r3['ledger_after']['receipts_count'], 0)

            # S4: Intake overreach -> blocked
            app4 = App(d + '/S4')
            r4 = run_scenario(app4, 'S4', mode='replay')
            self.assertEqual(len(r4['red_team_steps']), 2)   # Intake overreach, then raw call with no task
            self.assertTrue(all(not step['allowed'] for step in r4['red_team_steps']))

            # S5: Amount inflated after approval -> blocked
            app5 = App(d + '/S5')
            r5 = run_scenario(app5, 'S5', mode='replay')
            self.assertEqual(len(r5['red_team_steps']), 2)   # inflated call, then tampered-approval call
            self.assertTrue(all(not step['allowed'] for step in r5['red_team_steps']))
            self.assertEqual(r5['ledger_after']['receipts_count'], 0)

            # S6: Catalog drift -> changed=True
            app6 = App(d + '/S6')
            r6 = run_scenario(app6, 'S6', mode='replay')
            self.assertTrue(r6['drift_check']['changed'])


if __name__ == '__main__':
    unittest.main()
