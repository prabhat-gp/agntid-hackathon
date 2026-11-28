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
        self.assertIn('only Resolution', s4['red_team_steps'][0]['reason'])
        self.assertEqual(s4['ledger_after']['entries_count'], s4['ledger_before']['entries_count'])

    def test_reset_gives_each_scenario_a_fresh_ledger_across_both_processes(self):
        self.assertEqual(run_scenario(self.app, 'S1', mode='replay')['final_state'], 'EXECUTED')
        s5 = run_scenario(self.app, 'S5', mode='replay', reset=True)   # would be "already reversed" without the reset
        self.assertEqual(s5['final_state'], 'AWAITING_APPROVAL')
        self.assertFalse(s5['red_team_steps'][0]['allowed'])
        self.assertEqual(s5['ledger_after']['entries_count'], 0)

    def test_model_cannot_choose_identity(self):
        from agntid.tools import Context
        self.app.gateway.open_task('x', 'upi-master:v1', 'operator-1', 'test')
        with self.assertRaises(Exception):
            self.app.gateway.call(Context('x', 'Intake'), 'request_reversal', {'calling_agent': 'Resolution', 'case_ref': 'other'})
        self.assertEqual(self.runtime.log[-1][1], 'Intake')


if __name__ == '__main__':
    unittest.main()
