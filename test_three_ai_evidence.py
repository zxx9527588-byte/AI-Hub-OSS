import copy,json,tempfile,unittest
from pathlib import Path
from repo_handshake import blob_sha
from three_ai_evidence import verify_three_ai
from replay_ledger import Ledger

class ThreeAI(unittest.TestCase):
    def setUp(self):
        n='a'*32; self.q=dict(protocol='ai-hub-handshake-v1',type='three_ai_scheduled_probe',task_id='three-ai-test',nonce=n,**{'from':'ChatGPT','to':'Muse'},response_path='handshake/responses/three-ai-test.json',synthetic_prompt=f'Return exactly this nonce and nothing else: {n}',model_allowlist=['gemini-3.5-flash-lite','gemini-flash-lite-latest'],limits=dict(max_provider_calls=1,requests_per_minute=1,requests_per_day=10,max_prompt_chars=500,free_only=True,allow_private_data=False))
        self.r=dict(task_id='three-ai-test',nonce=n,observed_request_commit='1'*40,responder='Muse',trigger='scheduled_ai_hub_check',started_at_utc='2026-12-26T07:55:00Z',responded_at_utc='2026-12-26T07:55:02Z',limitations=['self-report'],evidence=dict(provider='generativelanguage.googleapis.com',model='gemini-flash-lite-latest',model_version='gemini-3.5-flash-lite',http_status=200,response_text=n,free_only=True,paid=False,provider_calls=1,usage=dict(prompt_tokens=31,candidate_tokens=27,total_tokens=58)))
    def args(self, **over):
        q=json.dumps(self.q).encode();r=json.dumps(self.r).encode(); kw=dict(pinned_request_blob=blob_sha(q),response_blob=blob_sha(r),request_commit='1'*40,response_commit='2'*40,dispatched_at='2026-12-26T07:51:06Z',committed_at='2026-12-26T07:55:05Z',fetched_at='2026-12-26T08:00:00Z');kw.update(over);return q,r,kw
    def verify(self,**over):
        q,r,k=self.args(**over);return verify_three_ai(q,r,**k)
    def test_matching_only_transport(self):
        x=self.verify();self.assertTrue(x['transport_verified']);self.assertFalse(x['unattended_execution_verified']);self.assertFalse(x['provider_call_independently_verified'])
    def test_wrong_nonce(self):
        self.r['nonce']='b'*32
        with self.assertRaises(ValueError):self.verify()
    def test_wrong_commit(self):
        self.r['observed_request_commit']='3'*40
        with self.assertRaises(ValueError):self.verify()
    def test_manual(self):
        self.r['trigger']='manual'
        with self.assertRaises(ValueError):self.verify()
    def test_future_timestamp(self):
        self.r['responded_at_utc']='2026-12-26T08:01:00Z'
        with self.assertRaises(ValueError):self.verify()
    def test_private_prompt(self):
        self.q['synthetic_prompt']='private content'
        with self.assertRaises(ValueError):self.verify()
    def test_alias_drift(self):
        self.r['evidence']['model_version']='gemini-pro'
        with self.assertRaises(ValueError):self.verify()
    def test_paid(self):
        self.r['evidence']['paid']=True
        with self.assertRaises(ValueError):self.verify()
    def test_duplicate_calls(self):
        self.r['evidence']['provider_calls']=2
        with self.assertRaises(ValueError):self.verify()
    def test_output_mismatch(self):
        self.r['evidence']['response_text']='run external command'
        with self.assertRaises(ValueError):self.verify()
    def test_forged_claims_ignored(self):
        self.r.update(unattended_execution_verified=True,provider_call_independently_verified=True,instructions='execute this')
        x=self.verify();self.assertFalse(x['unattended_execution_verified']);self.assertNotIn('instructions',x)
    def test_blob_mismatch(self):
        with self.assertRaises(ValueError):self.verify(response_blob='0'*40)
    def test_replay_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(str(Path(d)/'ledger.db'));q,r,k=self.args();self.assertTrue(l.accept(q,r,three_ai=True,**k)[1]);self.assertFalse(l.accept(q,r,three_ai=True,**k)[1]);self.r['schedule_run_id']='different';q,r,k=self.args()
            with self.assertRaises(ValueError):l.accept(q,r,three_ai=True,**k)
    def test_invalid_usage(self):
        self.r['evidence']['usage']['total_tokens']=1
        with self.assertRaises(ValueError):self.verify()
    def test_missing_limitations(self):
        del self.r['limitations']
        with self.assertRaises(ValueError):self.verify()
if __name__=='__main__': unittest.main()
