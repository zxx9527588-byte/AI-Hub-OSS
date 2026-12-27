import unittest, tempfile, threading, time, json
from pathlib import Path
from hub import init,Broker,server
from client import call
from handshake import new_challenge,task,verify,pages,record
class Handshake(unittest.TestCase):
    def test_loopback_mock_transport(self):
        with tempfile.TemporaryDirectory() as d:
            init(d); broker=Broker(d); srv=server(broker,0); th=threading.Thread(target=srv.serve_forever);th.start()
            try:
                url='http://127.0.0.1:'+str(srv.server_port); tokens=broker.tokens
                c=new_challenge('muse'); call(url,tokens['chatgpt'],'/tasks',task(c))
                t=call(url,tokens['muse'],'/claim',{'worker':'simulated-muse'})['task']
                call(url,tokens['muse'],'/result',{'id':t['id'],'worker':t['worker'],'lease':t['lease'],'result':c['nonce'],'state':'completed'})
                r=verify(c,list(pages(url,tokens['chatgpt']))[0]);self.assertTrue(r['transport_verified']);self.assertFalse(r['real_ai_verified'])
            finally:srv.shutdown();srv.server_close();th.join()
    def row(self,c):return {**task(c),'state':'completed','result':c['nonce'],'finished':101}
    def test_binding(self):
        c=new_challenge('muse',lambda:100);r=self.row(c)
        for k in ('agent','project','instruction','id','result','state'):
            self.assertFalse(verify(c,{**r,k:'wrong'},lambda:102)['transport_verified'],k)
    def test_expiry_and_time(self):
        c=new_challenge('muse',lambda:100);r=self.row(c)
        self.assertFalse(verify(c,r,lambda:1001)['transport_verified'])
        self.assertFalse(verify(c,{**r,'finished':99},lambda:102)['transport_verified'])
    def test_json_provider_claim_not_identity(self):
        c=new_challenge('gemini',lambda:100);r=self.row(c);r['result']=json.dumps({'nonce':c['nonce'],'provider':'claimed provider','real_ai_verified':True})
        out=verify(c,r,lambda:102);self.assertTrue(out['transport_verified']);self.assertFalse(out['real_ai_verified'])
    def test_pages(self):
        def fake(base,token,path):return {'tasks':[{'id':2}],'next_cursor':None} if '?' in path else {'tasks':[{'id':1}],'next_cursor':'c'}
        self.assertEqual([r['id'] for r in pages('x','x',transport=fake)],[1,2])
    def test_loop(self):
        with self.assertRaises(ValueError):list(pages('x','x',transport=lambda *a:{'tasks':[],'next_cursor':'c'}))
    def test_exclusive_record(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'record';record(p,{'x':1});self.assertEqual(p.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError):record(p,{'x':2})
