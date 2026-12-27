import concurrent.futures, tempfile, threading, unittest, uuid, urllib.error, sqlite3, os, stat, json
from pathlib import Path
from hub import init,Broker,server,WORKERS
from client import call
class HubTest(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory(); init(self.d.name); self.now=1000; self.b=Broker(self.d.name,clock=lambda:self.now); self.s=server(self.b,0); self.th=threading.Thread(target=self.s.serve_forever,daemon=True); self.th.start(); self.url='http://127.0.0.1:'+str(self.s.server_port)
    def tearDown(self): self.s.shutdown(); self.s.server_close(); self.th.join(); self.d.cleanup()
    def req(self,agent,path,body=None): return call(self.url,self.b.tokens.get(agent,'invalid'),path,body)
    def task(self,agent='muse',safe=False):
        d=dict(id=str(uuid.uuid4()),agent=agent,project='ExampleProject',instruction='Return connectivity evidence; no paid resources.',replay_safe=safe); self.req('chatgpt','/tasks',d); return d
    def claim(self,agent='muse',worker='w1'): return self.req(agent,'/claim',{'worker':worker})
    def result(self,t,agent='muse',result='TEST ONLY'): return self.req(agent,'/result',dict(id=t['id'],worker=t['worker'],lease=t['lease'],result=result))
    def err(self,status,agent,path,body=None):
        with self.assertRaises(urllib.error.HTTPError) as e: self.req(agent,path,body)
        self.assertEqual(e.exception.code,status)
    def test_four_workers_round_trip(self):
        for agent in WORKERS:
            d=self.task(agent); t=self.claim(agent)['task']; self.assertEqual(t['id'],d['id']); self.result(t,agent)
        self.assertEqual(len(self.req('chatgpt','/audit')['events']),12); self.assertTrue(all(r['state']=='completed' for r in self.req('owner','/tasks')['tasks']))
    def test_invalid_token(self): self.err(401,'fake','/tasks')
    def test_isolation(self):
        d=self.task(); t=self.claim()['task']; self.assertEqual(self.req('grok','/tasks')['tasks'],[]); self.err(404,'grok','/result',{'id':d['id'],'worker':'w1','lease':t['lease'],'result':'x'}); self.err(403,'grok','/tasks',d); self.err(403,'grok','/audit')
    def test_idempotent_enqueue(self):
        d=self.task(); self.assertTrue(self.req('chatgpt','/tasks',d)['duplicate']); d['replay_safe']=True; self.err(409,'chatgpt','/tasks',d)
    def test_concurrent_claim(self):
        d=self.task()
        with concurrent.futures.ThreadPoolExecutor(4) as pool: rs=list(pool.map(lambda i:self.claim(worker='w'+str(i)),range(4)))
        self.assertEqual(sum(r['task'] is not None for r in rs),1); self.assertEqual(sum(r.get('busy',False) for r in rs),3)
    def test_result_retry(self):
        self.task(); t=self.claim()['task']; self.result(t); self.assertTrue(self.result(t)['duplicate']); self.err(409,'muse','/result',dict(id=t['id'],worker=t['worker'],lease=t['lease'],result='changed'))
    def test_cancel(self):
        d=self.task(); t=self.claim()['task']; self.err(403,'chatgpt','/cancel',{'id':d['id']}); self.req('owner','/cancel',{'id':d['id']}); self.err(409,'muse','/result',dict(id=t['id'],worker=t['worker'],lease=t['lease'],result='late'))
    def test_persistence(self):
        d=self.task(); t=self.claim()['task']; recovered=Broker(self.d.name,clock=lambda:self.now); self.assertEqual(recovered.handle('muse','POST','/claim',{'worker':'w1'})['task']['lease'],t['lease'])
    def test_expired_unsafe_blocked(self):
        self.task(); t=self.claim()['task']; self.now+=301; self.err(409,'muse','/result',dict(id=t['id'],worker=t['worker'],lease=t['lease'],result='late')); self.assertIsNone(self.claim()['task']); self.assertEqual(self.req('owner','/tasks')['tasks'][0]['state'],'blocked')
    def test_safe_retry_limit_and_fencing(self):
        self.task(safe=True); old=self.claim()['task']; self.now+=301; t=self.claim(worker='w2')['task']; self.assertNotEqual(old['lease'],t['lease']); self.err(409,'muse','/result',dict(id=old['id'],worker=old['worker'],lease=old['lease'],result='late')); self.now+=301; t=self.claim(worker='w3')['task']; self.assertEqual(t['attempts'],3); self.now+=301; self.assertIsNone(self.claim()['task']); self.assertEqual(self.req('owner','/tasks')['tasks'][0]['state'],'blocked')
    def test_heartbeat(self):
        self.task(); t=self.claim()['task']; self.now+=250; self.req('muse','/heartbeat',dict(id=t['id'],worker=t['worker'],lease=t['lease'])); self.now+=250; self.result(t)
    def test_no_lease_in_listing(self):
        d=self.task(); self.claim(); self.assertNotIn('lease',self.req('owner','/tasks')['tasks'][0]); self.assertNotIn('lease',self.req('muse','/tasks')['tasks'][0]); self.assertNotIn('lease',self.req('chatgpt','/tasks',d)['task'])
    def test_legacy_claim_migration(self):
        d=self.task();
        with self.b.db() as c: c.execute("UPDATE tasks SET state='claimed' WHERE id=?",(d['id'],))
        Broker(self.d.name); Broker(self.d.name); self.assertEqual(self.req('owner','/tasks')['tasks'][0]['state'],'blocked'); self.assertEqual(sum(e['action']=='legacy_claim_blocked' for e in self.req('owner','/audit')['events']),1)
    def test_insecure_remote_rejected(self):
        with self.assertRaises(ValueError): call('http://example.org','secret','/tasks')
class LocalPrivacyTest(unittest.TestCase):
    @unittest.skipUnless(os.name=='posix','POSIX file permissions')
    def test_fresh_storage_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            data=Path(d)/'new'; init(data)
            self.assertEqual(stat.S_IMODE(data.stat().st_mode)&0o077,0)
            for name in ('tokens.json','queue.sqlite3'):
                self.assertEqual(stat.S_IMODE((data/name).stat().st_mode)&0o077,0)
    def test_short_role_tokens_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            init(d); p=Path(d)/'tokens.json'; tokens=json.loads(p.read_text()); tokens['muse']='short'; p.write_text(json.dumps(tokens))
            with self.assertRaises(ValueError): Broker(d)
if __name__=='__main__': unittest.main()
