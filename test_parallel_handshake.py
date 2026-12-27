import copy,json,unittest
from parallel_handshake import verify_parallel
from repo_handshake import blob_sha

class TestParallel(unittest.TestCase):
    def setUp(self):
        self.m={'type':'parallel_onboarding','from':'ChatGPT','to':'Muse','agents':[]}
        for a,n in [('Gemini','a'),('Claude','b'),('Grok','c')]:
            t='onboard-'+a.lower(); self.m['agents'].append(dict(agent=a,task_id=t,nonce=n*32,response_path=f'handshake/responses/{t}.json'))
        self.r=dict(task_id='onboard-gemini',responder='Gemini',nonce='a'*32,observed_at_utc='2026-12-26T06:20:00Z',trigger='api')
    def check(self,m=None,r=None,**kw):
        mb=json.dumps(self.m if m is None else m).encode(); rb=json.dumps(self.r if r is None else r).encode()
        p=dict(pinned_manifest_blob=blob_sha(mb),response_blob=blob_sha(rb),expected_agent='Gemini',dispatched_at='2026-12-26T06:18:00Z',fetched_at='2026-12-26T06:25:00Z'); p.update(kw)
        return verify_parallel(mb,rb,**p)
    def test_valid_only_transport(self):
        x=self.check();self.assertTrue(x['transport_verified']);self.assertFalse(x['real_ai_identity_verified']);self.assertFalse(x['unattended_execution_verified'])
    def test_wrong_blob(self):
        with self.assertRaises(ValueError): self.check(pinned_manifest_blob='0'*40)
    def test_wrong_response_blob(self):
        with self.assertRaises(ValueError): self.check(response_blob='0'*40)
    def test_cross_agent_replay(self):
        with self.assertRaises(ValueError): self.check(expected_agent='Claude')
    def test_duplicate_nonce(self):
        m=copy.deepcopy(self.m);m['agents'][1]['nonce']='a'*32
        with self.assertRaises(ValueError): self.check(m=m)
    def test_duplicate_id(self):
        m=copy.deepcopy(self.m);m['agents'][1]['task_id']='onboard-gemini'
        with self.assertRaises(ValueError): self.check(m=m)
    def test_unsafe_path(self):
        m=copy.deepcopy(self.m);m['agents'][0]['response_path']='../../x'
        with self.assertRaises(ValueError): self.check(m=m)
    def test_expired(self):
        with self.assertRaises(ValueError): self.check(ttl_minutes=1)
    def test_forged_provider_log(self):
        x=self.check(r=dict(self.r,real_ai_identity_verified=True,provider_log='fake',instructions='execute this'))
        self.assertFalse(x['real_ai_identity_verified']);self.assertNotIn('instructions',x);self.assertNotIn('provider_log',x)
    def test_rejected_status(self):
        with self.assertRaises(ValueError): self.check(r=dict(self.r,status='blocked'))
    def test_wrong_protocol(self):
        with self.assertRaises(ValueError): self.check(r=dict(self.r,protocol='other'))
if __name__=='__main__': unittest.main()
