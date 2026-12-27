import datetime as dt
import json, os, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from gemini_preflight import check,reserve
from gemini_adapter import handle

class TestPreflight(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=os.path.join(self.tmp.name,'attempts.db')
        self.now=dt.datetime.now(dt.timezone.utc)
        self.env={'GEMINI_API_KEY':'secret-not-real','GEMINI_MODEL':'gemini-test','GEMINI_FREE_TIER_VERIFIED':'yes','GEMINI_BILLING_DISABLED':'yes','GEMINI_VERIFIED_AT_UTC':self.now.strftime('%Y-%m-%dT%H:%M:%SZ'),'GEMINI_ATTEMPT_LEDGER':self.path}
        self.task={'agent':'gemini','project':'AI-Hub-Handshake','instruction':'RETURN_NONCE '+'a'*32}
    def test_no_secret_in_report(self):
        result=check(self.env,self.now)
        self.assertTrue(result['ready_for_single_attempt']);self.assertFalse(result['billing_independently_verified']);self.assertNotIn('secret-not-real',json.dumps(result))
    def test_missing_billing(self):
        with patch.dict(os.environ,{**self.env,'GEMINI_BILLING_DISABLED':'no'},clear=True),patch('urllib.request.build_opener') as o:
            self.assertEqual(handle(self.task)[0],'blocked');o.assert_not_called()
    def test_stale_future_attestation(self):
        for offset in (-90000,600):
            e={**self.env,'GEMINI_VERIFIED_AT_UTC':(self.now+dt.timedelta(seconds=offset)).strftime('%Y-%m-%dT%H:%M:%SZ')}
            self.assertFalse(check(e,self.now)['ready_for_single_attempt'])
    def test_ledger_required(self):
        self.assertFalse(check({**self.env,'GEMINI_ATTEMPT_LEDGER':'relative.db'},self.now)['ready_for_single_attempt'])
    def test_concurrent_reservation(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results=list(pool.map(lambda _:reserve('a'*32,self.path),range(10)))
        self.assertEqual(sum(results),1)
    def test_repeat_after_failure(self):
        with patch.dict(os.environ,self.env,clear=True),patch('urllib.request.build_opener') as o:
            o.return_value.open.side_effect=TimeoutError()
            self.assertEqual(handle(self.task)[0],'blocked');self.assertEqual(handle(self.task)[0],'blocked');self.assertEqual(o.return_value.open.call_count,1)
    def test_unavailable_ledger(self):
        with patch.dict(os.environ,{**self.env,'GEMINI_ATTEMPT_LEDGER':os.path.join(self.path,'bad.db')},clear=True),patch('urllib.request.build_opener') as o:
            self.assertEqual(handle(self.task)[0],'blocked');o.assert_not_called()
    def test_non_string_instruction(self):
        with patch('urllib.request.build_opener') as o:
            self.assertEqual(handle({**self.task,'instruction':[]})[0],'blocked');o.assert_not_called()
