const agents = ['owner','chatgpt','muse','grok','gemini','claude'];
const workers = agents.slice(2);
class Problem extends Error {constructor(status,message){super(message);this.status=status;}}
const check=(condition,status,message)=>{if(!condition)throw new Problem(status,message)};
const reply=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
const reqstr=(b,k,n)=>{const v=b[k];check(typeof v==='string'&&v.trim()&&v.length<=n,400,'Invalid '+k);return v;};
const uuid=(b)=>{const v=reqstr(b,'id',64);check(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(v),400,'Invalid UUID');return v;};
const publicRow=(r)=>{const {lease,actor,updated,...rest}=r;return rest;};
const encode=s=>new TextEncoder().encode(s);
async function digest(s){return new Uint8Array(await crypto.subtle.digest('SHA-256',encode(s)));}
async function equal(a,b){const x=await digest(a),y=await digest(b);let diff=0;for(let i=0;i<x.length;i++)diff|=x[i]^y[i];return diff===0;}
async function auth(request,env){
 const h=request.headers.get('authorization')||'';check(/^Bearer [A-Za-z0-9_-]{32,128}$/.test(h),401,'Invalid token');
 let tokens;try{tokens=JSON.parse(env.HUB_TOKENS);}catch{throw new Problem(503,'Auth unavailable');}
 check(tokens&&agents.every(a=>typeof tokens[a]==='string'&&/^[A-Za-z0-9_-]{32,128}$/.test(tokens[a]))&&new Set(agents.map(a=>tokens[a])).size===agents.length,503,'Auth unavailable');
 let actor=null;for(const a of agents)if(await equal(h.slice(7),tokens[a]))actor=a;check(actor,401,'Invalid token');return actor;
}
async function body(request){
 check((request.headers.get('content-type')||'').split(';')[0].trim().toLowerCase()==='application/json',415,'JSON required');
 const reader=request.body?.getReader();check(reader,400,'Body required');let length=0,chunks=[];
 while(true){const {done,value}=await reader.read();if(done)break;length+=value.length;if(length>65536){await reader.cancel();throw new Problem(413,'Payload too large');}chunks.push(value);}
 const all=new Uint8Array(length);let offset=0;for(const c of chunks){all.set(c,offset);offset+=c.length;}
 let b;try{b=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(all));}catch{throw new Problem(400,'Invalid JSON');}
 check(b&&typeof b==='object'&&!Array.isArray(b),400,'Object required');return b;
}
const all=async(s)=> (await s.all()).results;
const now=()=>Date.now()/1000;
// Explicit project allowlists, defaulting to this independent project only.
function projectScope(env,actor){
 let policy;try{policy=JSON.parse(env.HUB_PROJECTS??JSON.stringify(Object.fromEntries(agents.map(a=>[a,['AI-Hub','AI-Hub-Handshake']]))));}catch{throw new Problem(503,'Project policy unavailable');}
 check(policy&&typeof policy==='object'&&!Array.isArray(policy)&&agents.every(a=>Array.isArray(policy[a])&&policy[a].length<=20&&policy[a].every(p=>typeof p==='string'&&p.length>0&&p.length<=120)),503,'Project policy unavailable');
 const list=[...new Set(policy[actor])];return {list,sql:list.length?'('+list.map(()=>'?').join(',')+')':'(NULL)'};
}
async function rateLimit(db,env,actor,t){
 const limit=Number(env.HUB_RATE_PER_MINUTE??120);check(Number.isSafeInteger(limit)&&limit>=1&&limit<=600,503,'Rate policy unavailable');
 const minute=Math.floor(t/60);
 const r=await db.prepare(`INSERT INTO rate_limits(actor,minute,hits) VALUES(?,?,1) ON CONFLICT(actor) DO UPDATE SET minute=excluded.minute,hits=CASE WHEN rate_limits.minute<excluded.minute THEN 1 ELSE rate_limits.hits+1 END WHERE rate_limits.minute<excluded.minute OR (rate_limits.minute=excluded.minute AND rate_limits.hits<?)`).bind(actor,minute,limit).run();
 check(r.meta.changes,429,'Rate limit exceeded');
}
const leaseToken=()=>Array.from(crypto.getRandomValues(new Uint8Array(32)),x=>x.toString(16).padStart(2,'0')).join('');
function expiry(db,agent,t){return db.prepare(`UPDATE tasks SET state=CASE WHEN replay_safe=1 AND attempts<3 THEN 'queued' ELSE 'blocked' END,
 result=CASE WHEN replay_safe=1 AND attempts<3 THEN NULL ELSE 'Lease expired; review required' END,
 finished=CASE WHEN replay_safe=1 AND attempts<3 THEN NULL ELSE ? END,
 worker=NULL,lease=NULL,lease_until=NULL,actor='system',updated=? WHERE agent=? AND state='claimed' AND lease_until<=?`).bind(t,t,agent,t);}
export default {async fetch(request,env){try{
 const u=new URL(request.url),path=u.pathname,m=request.method;
 if(m==='GET'&&path==='/health')return reply({status:'ok',mode:'cloudflare-candidate',version:'0.5'});
 const actor=await auth(request,env),db=env.DB,supervisor=actor==='owner'||actor==='chatgpt';
 const t=now(),scope=projectScope(env,actor);await rateLimit(db,env,actor,t);
 const b=m==='POST'?await body(request):{};
 if(m==='GET'&&path==='/tasks'){
  // Bounded pages; old clients receive first page only. IDs provide stable pagination by creation + id.
  const cursor=u.searchParams.get('after');let ctime=-1,cid='';if(cursor){const [s,...parts]=cursor.split(':');ctime=Number(s);cid=parts.join(':');check(Number.isFinite(ctime)&&ctime>=0&&/^[0-9a-f-]{36}$/.test(cid),400,'Invalid cursor');}
  const where=supervisor?'':'agent=? AND ';const args=supervisor?[]:[actor];
  const rows=await all(db.prepare(`SELECT * FROM tasks WHERE ${where}project IN ${scope.sql} AND (created>? OR (created=? AND id>?)) ORDER BY created,id LIMIT 26`).bind(...args,...scope.list,ctime,ctime,cid));
  const page=rows.slice(0,25),last=page.at(-1);return reply({tasks:page.map(publicRow),next_cursor:rows.length>25?`${last.created}:${last.id}`:null});
 }
 if(m==='GET'&&path==='/audit'){
  check(supervisor,403,'Supervisor only');const after=Number(u.searchParams.get('after')||0);check(Number.isSafeInteger(after)&&after>=0,400,'Invalid cursor');
  const rows=await all(db.prepare(`SELECT audit.* FROM audit JOIN tasks ON audit.task=tasks.id WHERE audit.seq>? AND tasks.project IN ${scope.sql} ORDER BY audit.seq LIMIT 101`).bind(after,...scope.list));return reply({events:rows.slice(0,100),next_cursor:rows.length>100?rows[99].seq:null});
 }
 if(m==='POST'&&path==='/tasks'){
  check(supervisor,403,'Supervisor only');const id=uuid(b),agent=reqstr(b,'agent',20),project=reqstr(b,'project',120),instruction=reqstr(b,'instruction',16000),safe=b.replay_safe??false;
  check(workers.includes(agent)&&typeof safe==='boolean',400,'Invalid agent or replay_safe');
  check(scope.list.includes(project)&&projectScope(env,agent).list.includes(project),403,'Project not authorized');
  const [insert,read]=await db.batch([db.prepare(`INSERT INTO tasks(id,agent,project,instruction,state,created,replay_safe,actor,updated) VALUES(?,?,?,?,'queued',?,?,?,?) ON CONFLICT(id) DO NOTHING`).bind(id,agent,project,instruction,t,+safe,actor,t),db.prepare('SELECT * FROM tasks WHERE id=?').bind(id)]);
  const r=read.results[0];check(r.agent===agent&&r.project===project&&r.instruction===instruction&&r.replay_safe===+safe,409,'Task ID conflict');
  return reply(insert.meta.changes?{id,state:'queued'}:{task:publicRow(r),duplicate:true});
 }
 if(m==='POST'&&path==='/claim'){
  check(workers.includes(actor),403,'Worker only');const worker=reqstr(b,'worker',100),lease=leaseToken();
  const [,update,read]=await db.batch([expiry(db,actor,t),db.prepare(`UPDATE tasks SET state='claimed',claimed=?,worker=?,lease=?,lease_until=?,attempts=attempts+1,actor=?,updated=? WHERE id=(SELECT id FROM tasks WHERE agent=? AND state='queued' AND project IN ${scope.sql} ORDER BY created,id LIMIT 1) AND NOT EXISTS(SELECT 1 FROM tasks WHERE agent=? AND state='claimed')`).bind(t,worker,lease,t+300,actor,t,actor,...scope.list,actor),db.prepare(`SELECT * FROM tasks WHERE agent=? AND state='claimed' AND project IN ${scope.sql}`).bind(actor,...scope.list)]);
  const r=read.results[0];if(!r)return reply({task:null});if(r.worker!==worker)return reply({task:null,busy:true});return reply({task:r,resume:!update.meta.changes});
 }
 if(m==='POST'&&(path==='/heartbeat'||path==='/result')){
  check(workers.includes(actor),403,'Worker only');const id=uuid(b),worker=reqstr(b,'worker',100),lease=reqstr(b,'lease',100);
  const where=`id=? AND agent=? AND worker=? AND lease=? AND state='claimed' AND lease_until>? AND project IN ${scope.sql}`;const args=[id,actor,worker,lease,t,...scope.list];
  if(path==='/heartbeat'){
   const r=await db.prepare(`UPDATE tasks SET lease_until=?,updated=? WHERE ${where}`).bind(t+300,t,...args).run();check(r.meta.changes,409,'Stale lease');return reply({id,lease_until:t+300});
  }
  const state=b.state??'completed',result=reqstr(b,'result',32000);check(['completed','blocked'].includes(state),400,'Invalid state');
  const [write,read]=await db.batch([db.prepare(`UPDATE tasks SET state=?,result=?,finished=?,actor=?,updated=? WHERE ${where}`).bind(state,result,t,actor,t,...args),db.prepare(`SELECT * FROM tasks WHERE id=? AND agent=? AND project IN ${scope.sql}`).bind(id,actor,...scope.list)]);
  const r=read.results[0];check(r,404,'Task not found');check(r.worker===worker&&r.lease===lease&&r.state===state&&r.result===result,409,'Stale lease or conflicting result');return reply({id,state,...(!write.meta.changes?{duplicate:true}:{})});
 }
 if(m==='POST'&&path==='/cancel'){
  check(actor==='owner',403,'Owner only');const id=uuid(b);
  const [write,read]=await db.batch([db.prepare(`UPDATE tasks SET state='cancelled',finished=?,actor=?,updated=? WHERE id=? AND state IN ('queued','claimed') AND project IN ${scope.sql}`).bind(t,actor,t,id,...scope.list),db.prepare(`SELECT state FROM tasks WHERE id=? AND project IN ${scope.sql}`).bind(id,...scope.list)]);
  check(read.results.length,404,'Task not found');check(read.results[0].state==='cancelled',409,'Task final');return reply({id,state:'cancelled',...(!write.meta.changes?{duplicate:true}:{})});
 }
 throw new Problem(404,'Unknown endpoint');
 }catch(e){return reply({error:e instanceof Problem?e.message:'Internal error'},e instanceof Problem?e.status:500);}},
 async scheduled(controller,env,ctx){const t=now();ctx.waitUntil(env.DB.batch(workers.map(a=>expiry(env.DB,a,t))));}
};
