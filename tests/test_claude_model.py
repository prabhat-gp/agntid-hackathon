import json, os, unittest
from unittest.mock import patch, MagicMock
from agntid import model as m

GOOD={'issue':'DEBITED_NOT_CREDITED','utr':'412398765011','confidence':0.9,'explanation':'ok','path':'NONE',
      'tool_calls':[{'name':'get_transaction','arguments_json':'{"utr":"412398765011"}'}]}

def proc(envelope,code=0):
    return MagicMock(returncode=code,stdout=json.dumps(envelope),stderr='')

class TestClaudeCodeModel(unittest.TestCase):
    def test_command_disables_every_tool_surface(self):
        cmd=m.ClaudeCodeModel(model='sonnet',binary='claude').command('Intake',{'case_id':'c1'})
        self.assertEqual(cmd[:2],['claude','-p'])
        for flag in ('--json-schema','--strict-mcp-config','--disable-slash-commands','--no-session-persistence','--system-prompt'):
            self.assertIn(flag,cmd)
        self.assertEqual(cmd[cmd.index('--tools')+1],'')
        self.assertEqual(cmd[cmd.index('--setting-sources')+1],'')
        self.assertEqual(cmd[cmd.index('--model')+1],'sonnet')
        self.assertNotIn('--dangerously-skip-permissions',cmd)

    @patch.dict(os.environ,{'ANTHROPIC_API_KEY':'should-not-pass','HOME':'/tmp'},clear=False)
    @patch('agntid.model.subprocess.run')
    def test_infer_success_and_no_api_key_passed(self,run):
        run.return_value=proc({'type':'result','subtype':'success','is_error':False,'session_id':'s1','permission_denials':[],'structured_output':GOOD})
        out=m.ClaudeCodeModel(model='haiku',binary='claude').infer('Intake',{'case_id':'c1'})
        self.assertEqual(out['utr'],'412398765011')
        self.assertEqual(out['_provider'],'Claude haiku via Claude Code CLI')
        self.assertEqual(out['_turn_id'],'s1')
        self.assertNotIn('ANTHROPIC_API_KEY',run.call_args.kwargs['env'])

    @patch('agntid.model.subprocess.run')
    def test_errors_become_model_unavailable(self,run):
        bad=[proc({'subtype':'error_max_turns','is_error':True}),
             proc({'subtype':'success','is_error':False,'permission_denials':[{'tool_name':'Bash'}],'structured_output':GOOD}),
             proc({'subtype':'success','is_error':False,'structured_output':GOOD|{'confidence':'0.9'}}),
             MagicMock(returncode=1,stdout='not json',stderr='login required')]
        for value in bad:
            run.return_value=value
            with self.assertRaises(m.ModelUnavailable):
                m.ClaudeCodeModel(binary='claude').infer('Intake',{})

class TestProviderSelection(unittest.TestCase):
    def test_explicit_providers(self):
        with patch.dict(os.environ,{'AGNTID_PROVIDER':'claude'}): self.assertIsInstance(m.default_model(),m.ClaudeCodeModel)
        with patch.dict(os.environ,{'AGNTID_PROVIDER':'agy'}): self.assertIsInstance(m.default_model(),m.AgyModel)
        with patch.dict(os.environ,{'AGNTID_PROVIDER':'nope'}), self.assertRaises(ValueError): m.default_model()

    def test_auto_prefers_agy_then_claude(self):
        env={k:v for k,v in os.environ.items() if k not in ('AGY_BIN','CLAUDE_BIN','AGNTID_PROVIDER')}
        exists=lambda self: False
        with patch.dict(os.environ,env,clear=True), patch('agntid.model.Path.exists',exists):
            with patch('agntid.model.shutil.which',lambda b:'/bin/'+b): self.assertIsInstance(m.default_model(),m.AgyModel)
            with patch('agntid.model.shutil.which',lambda b:'/bin/claude' if b=='claude' else None): self.assertIsInstance(m.default_model(),m.ClaudeCodeModel)

if __name__=='__main__': unittest.main()
