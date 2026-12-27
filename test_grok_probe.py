import unittest, json, hashlib
from grok_probe import verify
from repo_handshake import blob_sha

class GrokProbeTest(unittest.TestCase):
    def setUp(self):
        self.q=dict(schema='ai-hub-grok-probe/1',task_id='grok-auto-1234abcd',recipient='Grok',nonce='1234abcdbbbbbbbbbbbbbbbbbbbbbbbb',operation='synthetic_summary',values=[12,18,30],expected_response_path='coordination/grok/responses/grok-auto-1234abcd.json')
        self.r=dict(schema=self.q['schema'],task_id=self.q['task_id'],nonce=self.q['nonce'],responder='Grok',status='completed',sum=60,mean=20,trigger='scheduled',extra_paid_usage=False,observed_at_utc='2026-12-26T09:20:00Z')
    def run_probe(self, **kwargs):
        q=(json.dumps(self.q,indent=2)+'\n').encode(); self.r.setdefault('request_blob_sha',blob_sha(q)); r=json.dumps(self.r).encode()
        args=dict(request_blob=blob_sha(q),response_blob=blob_sha(r),dispatched_at='2026-12-26T09:15:00Z',committed_at='2026-12-26T09:21:00Z',fetched_at='2026-12-26T09:22:00Z');args.update(kwargs)
        return verify(q,r,**args)
    def test_valid(self):
        self.assertEqual(self.run_probe()['status'],'repository_content_verified')
    def test_manual_not_auto(self):
        self.r['trigger']='manual';self.assertFalse(self.run_probe()['unattended_execution_verified'])
    def test_no_attestation(self):
        r=self.run_probe();self.assertFalse(r['billing_independently_verified']);self.assertFalse(r['provider_identity_verified']);self.assertFalse(r['retry_allowed'])
    def test_bad_blob(self):
        with self.assertRaises(ValueError):self.run_probe(response_blob='0'*40)
    def test_bad_nonce(self):
        self.r['nonce']='0'*32
        with self.assertRaises(ValueError):self.run_probe()
    def test_bad_math(self):
        self.r['sum']=61
        with self.assertRaises(ValueError):self.run_probe()
    def test_bad_cost(self):
        self.r['extra_paid_usage']=True
        with self.assertRaises(ValueError):self.run_probe()
    def test_bad_time(self):
        self.r['observed_at_utc']='2026-12-25T09:20:00Z'
        with self.assertRaises(ValueError):self.run_probe()
    def test_unknown_request_field(self):
        self.q['instruction']='arbitrary'
        with self.assertRaises(ValueError):self.run_probe()
    def test_synthetic_request_blob_binding(self):
        q=(json.dumps(self.q,indent=2)+'\n').encode()
        self.assertEqual(blob_sha(q),hashlib.sha1(b'blob '+str(len(q)).encode()+b'\0'+q).hexdigest())
        self.assertNotEqual(blob_sha(q),blob_sha(q+b' '))
