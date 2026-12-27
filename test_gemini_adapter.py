import unittest,os,json,tempfile,datetime
from unittest.mock import patch,MagicMock
from gemini_adapter import handle
class TestGemini(unittest.TestCase):
    def setUp(self):
        self.task={'agent':'gemini','project':'AI-Hub-Handshake','instruction':'RETURN_NONCE '+'a'*32}
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.env={'GEMINI_API_KEY':'fake-test-key','GEMINI_MODEL':'gemini-test','GEMINI_FREE_TIER_VERIFIED':'yes','GEMINI_BILLING_DISABLED':'yes','GEMINI_VERIFIED_AT_UTC':datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),'GEMINI_ATTEMPT_LEDGER':os.path.join(self.tmp.name,'attempts.db')}
    def test_no_credentials(self):
        with patch.dict(os.environ,{},clear=True),patch('urllib.request.build_opener') as o:
            self.assertEqual(handle(self.task)[0],'blocked');o.assert_not_called()
    def test_project_isolation(self):
        with patch('urllib.request.build_opener') as o:
            self.assertEqual(handle({**self.task,'project':'AID'})[0],'blocked');o.assert_not_called()
    def test_mock_provider_response(self):
        with patch.dict(os.environ,self.env,clear=True),patch('urllib.request.build_opener') as o:
            o.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps({'candidates':[{'content':{'parts':[{'text':'a'*32}]}}]}).encode()
            self.assertEqual(handle(self.task)[0],'completed');self.assertIn('generativelanguage.googleapis.com',o.return_value.open.call_args.args[0].full_url)
    def test_http_error_no_retry(self):
        import urllib.error
        with patch.dict(os.environ,self.env,clear=True),patch('urllib.request.build_opener') as o:
            o.return_value.open.side_effect=urllib.error.HTTPError('https://example.invalid',429,'limited',{},None)
            self.assertEqual(handle(self.task)[0],'blocked');self.assertEqual(o.return_value.open.call_count,1)
