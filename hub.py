"""Local AI message broker, Python 3.10+, no third-party dependencies."""
import argparse, hashlib, hmac, json, os, secrets, sqlite3, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from contextlib import contextmanager
from urllib.parse import urlsplit

AGENTS = ('owner','chatgpt','muse','grok','gemini','claude')
WORKERS = AGENTS[2:]
LIMIT = 65536
class Problem(Exception):
    def __init__(self, status, message): self.status, self.message = status, message

def init(directory):
    directory=Path(directory); directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    p=directory/'tokens.json'
    fd=os.open(p, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
    with os.fdopen(fd,'w') as f: json.dump({a:secrets.token_urlsafe(32) for a in AGENTS},f,indent=2)
    Broker(directory)

class Broker:
    def __init__(self,directory, clock=time.time):
        self.clock=clock
        self.directory=Path(directory)
        self.tokens=json.loads((self.directory/'tokens.json').read_text())
        if not isinstance(self.tokens,dict) or set(self.tokens)!=set(AGENTS) or any(not isinstance(t,str) or len(t)<32 for t in self.tokens.values()) or len(set(self.tokens.values()))!=len(AGENTS): raise ValueError('Invalid tokens')
        # Create new database files with owner-only permissions on POSIX.
        # Existing files are not silently chmodded; review their permissions before reuse.
        try:
            fd=os.open(self.directory/'queue.sqlite3',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError: pass
        else: os.close(fd)
        with self.db() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, agent TEXT NOT NULL, project TEXT NOT NULL, instruction TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL, claimed REAL, result TEXT, finished REAL);
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, task TEXT NOT NULL);''')
            # Atomic, repeatable migration. Legacy in-flight tasks require review.
            c.execute('BEGIN IMMEDIATE')
            columns={r['name'] for r in c.execute('PRAGMA table_info(tasks)')}
            for name,kind in [('worker','TEXT'),('lease','TEXT'),('lease_until','REAL'),('attempts','INTEGER NOT NULL DEFAULT 0'),('replay_safe','INTEGER NOT NULL DEFAULT 0')]:
                if name not in columns: c.execute(f'ALTER TABLE tasks ADD COLUMN {name} {kind}')
            for row in c.execute("SELECT id FROM tasks WHERE state='claimed' AND lease IS NULL").fetchall():
                c.execute("UPDATE tasks SET state='blocked',result='Legacy claim requires owner review',finished=? WHERE id=?",(self.clock(),row['id']))
                self.audit(c,'system','legacy_claim_blocked',row['id'])
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.directory/'queue.sqlite3',timeout=10); c.row_factory=sqlite3.Row
        try:
            with c: yield c
        finally: c.close()
    def authenticate(self, header):
        if not header.startswith('Bearer '): raise Problem(401,'Missing bearer token')
        value=header[7:]
        for agent, token in self.tokens.items():
            if hmac.compare_digest(value.encode(),token.encode()): return agent
        raise Problem(401,'Invalid bearer token')
    @staticmethod
    def audit(c,actor,action,task): c.execute('INSERT INTO audit(at,actor,action,task) VALUES(?,?,?,?)',(time.time(),actor,action,task))
    @staticmethod
    def required(d,k,n):
        v=d.get(k)
        if not isinstance(v,str) or not v.strip() or len(v)>n: raise Problem(400,'Invalid '+k)
        return v
    @staticmethod
    def public(row):
        return {k:row[k] for k in row.keys() if k!='lease'}
    def expire(self,c,actor):
        now=self.clock()
        for row in c.execute("SELECT * FROM tasks WHERE agent=? AND state='claimed' AND lease_until<=?",(actor,now)).fetchall():
            retry=bool(row['replay_safe']) and row['attempts']<3
            c.execute("UPDATE tasks SET state=?,worker=NULL,lease=NULL,lease_until=NULL,result=?,finished=? WHERE id=?",('queued' if retry else 'blocked',None if retry else 'Lease expired; review required',None if retry else now,row['id']))
            self.audit(c,'system','lease_requeue' if retry else 'lease_blocked',row['id'])
    def handle(self, actor, method, path, body):
        supervisor=actor in ('owner','chatgpt')
        with self.db() as c:
            if method=='GET' and path=='/tasks':
                rows=c.execute('SELECT * FROM tasks ORDER BY created' if supervisor else 'SELECT * FROM tasks WHERE agent=? ORDER BY created',() if supervisor else (actor,)).fetchall()
                return {'tasks':[self.public(r) for r in rows]}
            if method=='GET' and path=='/audit':
                if not supervisor: raise Problem(403,'Supervisor only')
                return {'events':[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY seq')]}
            if method=='POST' and path=='/tasks':
                if not supervisor: raise Problem(403,'Supervisor only')
                tid=self.required(body,'id',64)
                try: uuid.UUID(tid)
                except ValueError: raise Problem(400,'id must be UUID')
                agent=self.required(body,'agent',20); project=self.required(body,'project',120); instruction=self.required(body,'instruction',16000)
                if agent not in WORKERS: raise Problem(400,'Unknown worker')
                safe=body.get('replay_safe',False)
                if type(safe) is not bool: raise Problem(400,'Invalid replay_safe')
                c.execute('BEGIN IMMEDIATE')
                old=c.execute('SELECT * FROM tasks WHERE id=?',(tid,)).fetchone()
                if old:
                    if (old['agent'],old['project'],old['instruction'],bool(old['replay_safe']))!=(agent,project,instruction,safe): raise Problem(409,'Task ID reused with different content')
                    return {'task':self.public(old),'duplicate':True}
                c.execute('INSERT INTO tasks(id,agent,project,instruction,state,created,replay_safe) VALUES(?,?,?,?,?,?,?)',(tid,agent,project,instruction,'queued',self.clock(),int(safe)))
                self.audit(c,actor,'enqueue',tid)
                return {'id':tid,'state':'queued'}
            if method=='POST' and path=='/claim':
                if actor not in WORKERS: raise Problem(403,'Worker only')
                worker=self.required(body,'worker',100)
                c.execute('BEGIN IMMEDIATE'); self.expire(c,actor)
                row=c.execute("SELECT * FROM tasks WHERE agent=? AND state='claimed' ORDER BY claimed LIMIT 1",(actor,)).fetchone()
                if row:
                    if row['worker']!=worker: return {'task':None,'busy':True}
                    return {'task':dict(row),'resume':True}
                row=c.execute("SELECT * FROM tasks WHERE agent=? AND state='queued' ORDER BY created LIMIT 1",(actor,)).fetchone()
                if not row: return {'task':None}
                now=self.clock()
                c.execute("UPDATE tasks SET state='claimed',claimed=?,worker=?,lease=?,lease_until=?,attempts=attempts+1 WHERE id=?",(now,worker,secrets.token_urlsafe(32),now+300,row['id']))
                self.audit(c,actor,'claim',row['id'])
                return {'task':dict(c.execute('SELECT * FROM tasks WHERE id=?',(row['id'],)).fetchone()),'resume':False}
            if method=='POST' and path in ('/result','/heartbeat'):
                if actor not in WORKERS: raise Problem(403,'Worker only')
                tid=self.required(body,'id',64); worker=self.required(body,'worker',100); lease=self.required(body,'lease',100)
                c.execute('BEGIN IMMEDIATE')
                row=c.execute('SELECT * FROM tasks WHERE id=? AND agent=?',(tid,actor)).fetchone()
                if not row: raise Problem(404,'Task not found')
                if row['worker']!=worker or not hmac.compare_digest((row['lease'] or '').encode(),lease.encode()): raise Problem(409,'Stale or foreign lease')
                if path=='/result':
                    result=self.required(body,'result',32000); state=body.get('state','completed')
                    if state not in ('completed','blocked'): raise Problem(400,'Invalid state')
                    if row['state']==state and row['result']==result: return {'id':tid,'state':state,'duplicate':True}
                if row['state']!='claimed' or row['lease_until']<=self.clock(): raise Problem(409,'Lease expired or task final')
                if path=='/heartbeat':
                    until=self.clock()+300
                    c.execute('UPDATE tasks SET lease_until=? WHERE id=?',(until,tid)); self.audit(c,actor,'heartbeat',tid)
                    return {'id':tid,'lease_until':until}
                c.execute('UPDATE tasks SET state=?,result=?,finished=? WHERE id=?',(state,result,self.clock(),tid)); self.audit(c,actor,state,tid)
                return {'id':tid,'state':state}
            if method=='POST' and path=='/cancel':
                if actor!='owner': raise Problem(403,'Owner only')
                tid=self.required(body,'id',64); c.execute('BEGIN IMMEDIATE')
                row=c.execute('SELECT * FROM tasks WHERE id=?',(tid,)).fetchone()
                if not row: raise Problem(404,'Task not found')
                if row['state']=='cancelled': return {'id':tid,'state':'cancelled','duplicate':True}
                if row['state'] not in ('queued','claimed'): raise Problem(409,'Task already final')
                c.execute("UPDATE tasks SET state='cancelled',finished=? WHERE id=?",(time.time(),tid)); self.audit(c,actor,'cancel',tid)
                return {'id':tid,'state':'cancelled'}
            raise Problem(404,'Unknown endpoint')

def server(broker, port=8765):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup(); self.connection.settimeout(10)
        def log_message(self,*args): pass
        def reply(self,status,data):
            raw=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
        def dispatch(self):
            try:
                path=urlsplit(self.path).path
                if self.command=='GET' and path=='/health': self.reply(200,{'status':'ok','mode':'local','version':'0.2'}); return
                actor=broker.authenticate(self.headers.get('Authorization','')); body={}
                if self.command=='POST':
                    try: n=int(self.headers.get('Content-Length','0'))
                    except ValueError: raise Problem(400,'Invalid length')
                    if n<0 or n>LIMIT: raise Problem(413,'Payload too large')
                    try: body=json.loads(self.rfile.read(n)) if n else {}
                    except (ValueError,UnicodeError): raise Problem(400,'Invalid JSON')
                    if not isinstance(body,dict): raise Problem(400,'Object required')
                self.reply(200,broker.handle(actor,self.command,path,body))
            except Problem as e: self.reply(e.status,{'error':e.message})
            except Exception: self.reply(500,{'error':'Internal error'})
        do_GET=do_POST=dispatch
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['init','serve']); p.add_argument('--data',default='private_data'); p.add_argument('--port',type=int,default=8765); a=p.parse_args()
    if a.command=='init': init(a.data); print('Initialized private tokens and database; do not share tokens.json')
    else: server(Broker(a.data),a.port).serve_forever()
