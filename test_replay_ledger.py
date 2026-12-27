import json, tempfile, unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from replay_ledger import Ledger
from repo_handshake import blob_sha

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.db'; self.ledger=Ledger(self.path)
        self.q={'protocol':'ai-hub-handshake/1','task_id':'muse-auto-12345678','from':'ChatGPT','to':'Muse','type':'synthetic_nonce_echo','status':'pending','nonce':'12345678aaaaaaaaaaaaaaaaaaaaaaaa','response_path':'handshake/responses/muse-auto-12345678.json'}
        self.r={'protocol':self.q['protocol'],'task_id':self.q['task_id'],'responder':'Muse','nonce':self.q['nonce'],'status':'received','observed_at_utc':'2026-12-26T06:19:00Z','trigger':'scheduled'}
    def accept(self,r=None,q=None,**kw):
        qb=json.dumps(self.q if q is None else q).encode();rb=json.dumps(self.r if r is None else r).encode()
        args=dict(pinned_request_blob=blob_sha(qb),response_blob=blob_sha(rb),dispatched_at='2026-12-26T06:04:00Z',fetched_at='2026-12-26T06:21:00Z');args.update(kw)
        return self.ledger.accept(qb,rb,**args)
    def test_nonconforming_response_shape_rejected(self):
        with self.assertRaises(ValueError): self.accept({'task_id':self.q['task_id'],'nonce':'12345678','status':'acknowledged','responder':'Muse','responded_at':'2026-12-26T06:19:00Z'})
        self.assertTrue(self.accept()[1])
    def test_retry_idempotent(self):
        a,new=self.accept();b,again=self.accept();self.assertTrue(new);self.assertFalse(again);self.assertEqual(a,b)
    def test_conflicting_valid_result(self):
        self.accept()
        with self.assertRaises(ValueError): self.accept(dict(self.r,trigger='manual'))
    def test_persistent(self):
        self.accept();self.ledger=Ledger(self.path);self.assertFalse(self.accept()[1])
    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=4) as ex: results=list(ex.map(lambda _:self.accept()[1],range(8)))
        self.assertEqual(sum(results),1)
    def test_never_grants_identity(self):
        a,_=self.accept(dict(self.r,real_ai_identity_verified=True,unattended_execution_verified=True));self.assertFalse(a['real_ai_identity_verified']);self.assertFalse(a['unattended_execution_verified'])
    def test_untrusted_blob(self):
        with self.assertRaises(ValueError): self.accept(response_blob='0'*40)
        self.assertTrue(self.accept()[1])
