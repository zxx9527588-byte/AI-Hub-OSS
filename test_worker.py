import unittest,tempfile,threading,uuid,sqlite3,json
from hub import Broker,init,server
from worker import run_once,demo
from client import call
class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory();init(self.d.name);self.b=Broker(self.d.name);self.s=server(self.b,0);self.t=threading.Thread(target=self.s.serve_forever,daemon=True);self.t.start();self.u='http://127.0.0.1:'+str(self.s.server_port)
    def tearDown(self): self.s.shutdown();self.s.server_close();self.t.join();self.d.cleanup()
    def enqueue(self):
        task={'id':str(uuid.uuid4()),'agent':'muse','project':'TEST','instruction':'Transport validation only'};call(self.u,self.b.tokens['chatgpt'],'/tasks',task);return task
    def test_demo_never_claims_real_result(self):
        self.enqueue();r=run_once(self.u,self.b.tokens['muse'],'w1',demo);self.assertEqual(r['state'],'blocked');self.assertIn('DEMO ONLY',call(self.u,self.b.tokens['owner'],'/tasks')['tasks'][0]['result'])
    def test_adapter_roundtrip_and_no_secrets(self):
        self.enqueue()
        def adapter(t):
            self.assertNotIn('lease',t);self.assertNotIn('worker',t);return 'completed','LOCAL MOCK'
        self.assertEqual(run_once(self.u,self.b.tokens['muse'],'w1',adapter)['state'],'completed');self.assertIsNone(run_once(self.u,self.b.tokens['muse'],'w1',adapter))
    def test_resume_blocks_without_replay(self):
        self.enqueue();call(self.u,self.b.tokens['muse'],'/claim',{'worker':'w1'})
        def fail(t): self.fail('Must not re-execute')
        self.assertEqual(run_once(self.u,self.b.tokens['muse'],'w1',fail)['state'],'blocked')
    def test_actual_v01_schema_migration(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'tokens.json').write_text(json.dumps(self.b.tokens));c=sqlite3.connect(p/'queue.sqlite3');c.executescript("CREATE TABLE tasks(id TEXT PRIMARY KEY, agent TEXT NOT NULL, project TEXT NOT NULL, instruction TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL, claimed REAL, result TEXT, finished REAL); CREATE TABLE audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, task TEXT NOT NULL);");c.execute("INSERT INTO tasks(id,agent,project,instruction,state,created) VALUES('old','muse','x','x','claimed',0)");c.commit();c.close();b=Broker(d);self.assertEqual(b.handle('owner','GET','/tasks',{})['tasks'][0]['state'],'blocked');Broker(d);self.assertEqual(len(b.handle('owner','GET','/audit',{})['events']),1)
