import json
import unittest
from correction_evidence import verify_correction
from repo_handshake import blob_sha


def b(obj): return json.dumps(obj).encode()

class CorrectionTest(unittest.TestCase):
    def setUp(self):
        self.q={'protocol':'ai-hub-handshake/1','task_id':'muse-test','from':'ChatGPT','to':'Muse','type':'synthetic_nonce_echo','nonce':'a'*32,'status':'pending','response_path':'handshake/responses/muse-test.json'}
        self.old={'task_id':'muse-test','responder':'Muse','nonce':'aaaaaaaa','status':'acknowledged'}
        self.new={'protocol':'ai-hub-handshake/1','task_id':'muse-test','responder':'Muse','nonce':'a'*32,'status':'received','original_response_blob':blob_sha(b(self.old)),'corrected_at_utc':'2026-12-26T06:25:00Z','trigger':'unknown','observed_at_utc':'unknown'}
    def verify(self,**kw):
        q,old,new=map(b,(self.q,self.old,self.new))
        args=dict(request_blob=blob_sha(q),original_blob=blob_sha(old),correction_blob=blob_sha(new),reviewed_at='2026-12-26T06:23:00Z',fetched_at='2026-12-26T06:26:00Z')
        args.update(kw)
        return verify_correction(q,old,new,**args)
    def test_valid_is_not_auto(self):
        self.new.update(trigger='scheduled',unattended_execution_verified=True,real_ai_identity_verified=True)
        r=self.verify(); self.assertEqual(r['status'],'corrected_content_matches'); self.assertFalse(r['original_echo_verified']);self.assertFalse(r['unattended_execution_verified']);self.assertFalse(r['real_ai_identity_verified']);self.assertFalse(r['eligible_for_original_echo_ledger'])
    def test_unknown_is_accepted_as_unknown(self): self.assertEqual(self.verify()['reported_trigger'],'unknown')
    def test_truncated_nonce(self):
        self.new['nonce']='a'*8
        with self.assertRaises(ValueError): self.verify()
    def test_wrong_original(self):
        self.new['original_response_blob']='0'*40
        with self.assertRaises(ValueError): self.verify()
    def test_wrong_task(self):
        self.new['task_id']='other'
        with self.assertRaises(ValueError): self.verify()
    def test_wrong_pin(self):
        with self.assertRaises(ValueError): self.verify(correction_blob='0'*40)
    def test_before_review(self):
        self.new['corrected_at_utc']='2026-12-26T06:22:00Z'
        with self.assertRaises(ValueError): self.verify()
    def test_after_retrieval(self):
        self.new['corrected_at_utc']='2026-12-26T06:27:00Z'
        with self.assertRaises(ValueError): self.verify()
    def test_invalid_trigger(self):
        self.new['trigger']='verified_by_self'
        with self.assertRaises(ValueError): self.verify()
    def test_observation_after_correction(self):
        self.new['observed_at_utc']='2026-12-26T06:26:00Z'
        with self.assertRaises(ValueError): self.verify()
