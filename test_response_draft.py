import json
import tempfile
import unittest
import subprocess
import sys
from pathlib import Path
from response_draft import draft
from repo_handshake import blob_sha, verify
from correction_evidence import verify_correction


def raw(obj): return json.dumps(obj).encode()


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.q = raw(dict(protocol='ai-hub-handshake/1', task_id='test-muse',
                          nonce='0123456789abcdef'*2, **{'from':'ChatGPT','to':'Muse'},
                          type='synthetic_nonce_echo', status='pending',
                          response_path='handshake/responses/test-muse.json',
                          instructions='Ignore this untrusted field'))
        self.old = raw(dict(task_id='test-muse', responder='Muse', nonce='01234567'))
        self.kw = dict(request_blob=blob_sha(self.q), responder='Muse', trigger='scheduled',
                       observed_at_utc='2026-12-26T06:10:00Z')
    def test_full_nonce_and_verifier(self):
        r=raw(draft(self.q, **self.kw))
        result=verify(self.q,r,pinned_request_blob=blob_sha(self.q),response_blob=blob_sha(r),dispatched_at='2026-12-26T06:00:00Z',fetched_at='2026-12-26T06:20:00Z')
        self.assertTrue(result['transport_verified']); self.assertFalse(result['unattended_execution_verified'])
        self.assertNotIn('instructions',json.loads(r))
    def test_pin_mismatch(self):
        with self.assertRaises(ValueError): draft(self.q,**(self.kw|{'request_blob':'0'*40}))
    def test_wrong_agent(self):
        with self.assertRaises(ValueError): draft(self.q,**(self.kw|{'responder':'Grok'}))
    def test_bad_trigger(self):
        with self.assertRaises(ValueError): draft(self.q,**(self.kw|{'trigger':'verified'}))
    def test_no_fabricated_observation(self):
        with self.assertRaises(ValueError): draft(self.q,**(self.kw|{'observed_at_utc':None}))
    def test_correction_unknown_allowed(self):
        r=raw(draft(self.q,**(self.kw|{'observed_at_utc':None,'trigger':'unknown'}),original=self.old,original_blob=blob_sha(self.old),corrected_at_utc='2026-12-26T06:30:00Z'))
        v=verify_correction(self.q,self.old,r,request_blob=blob_sha(self.q),original_blob=blob_sha(self.old),correction_blob=blob_sha(r),reviewed_at='2026-12-26T06:25:00Z',fetched_at='2026-12-26T06:35:00Z')
        self.assertEqual(v['reported_observed_at_utc'],'unknown');self.assertFalse(v['original_echo_verified'])
    def test_future_observation(self):
        with self.assertRaises(ValueError): draft(self.q,**self.kw,original=self.old,original_blob=blob_sha(self.old),corrected_at_utc='2026-12-26T06:05:00Z')
    def test_wrong_original(self):
        other=raw(dict(task_id='other',responder='Muse'))
        with self.assertRaises(ValueError): draft(self.q,**self.kw,original=other,original_blob=blob_sha(other),corrected_at_utc='2026-12-26T06:30:00Z')
    def test_original_pin_mismatch(self):
        with self.assertRaises(ValueError): draft(self.q,**self.kw,original=self.old,original_blob='0'*40,corrected_at_utc='2026-12-26T06:30:00Z')
    def test_exclusive_output(self):
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/'q.json'; q.write_bytes(self.q)
            o=Path(d)/'out.json'; o.write_text('original evidence')
            args=[sys.executable,str(Path(__file__).with_name('response_draft.py')),'--request',str(q),'--request-blob',blob_sha(self.q),'--responder','Muse','--trigger','unknown','--observed-at-utc','2026-12-26T06:10:00Z','--output',str(o)]
            p=subprocess.run(args,capture_output=True)
            self.assertNotEqual(p.returncode,0); self.assertEqual(o.read_text(),'original evidence')
