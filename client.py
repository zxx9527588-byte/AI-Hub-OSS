"""Transport client; no external AI calls. Use HTTPS except for loopback."""
import argparse,json,os,urllib.request,uuid
from urllib.parse import urlsplit
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def call(base, token, path, body=None):
    u=urlsplit(base)
    if u.username or u.password or u.query or u.fragment or not u.hostname or (u.scheme!='https' and not (u.scheme=='http' and u.hostname in ('127.0.0.1','localhost','::1'))):
        raise ValueError('HTTPS required except loopback; no URL credentials')
    req=urllib.request.Request(base.rstrip('/')+path,data=None if body is None else json.dumps(body,ensure_ascii=False).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as r: return json.load(r)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['tasks','audit','enqueue','claim','result','heartbeat','cancel']); p.add_argument('--url',default='http://127.0.0.1:8765'); p.add_argument('--id'); p.add_argument('--agent'); p.add_argument('--project'); p.add_argument('--text'); p.add_argument('--state',default='completed'); p.add_argument('--replay-safe',action='store_true'); a=p.parse_args()
    token=os.environ.get('AI_HUB_TOKEN'); worker=os.environ.get('AI_HUB_WORKER'); lease=os.environ.get('AI_HUB_LEASE')
    if not token: p.error('Set AI_HUB_TOKEN privately')
    auth={'id':a.id,'worker':worker,'lease':lease}
    paths={'tasks':('/tasks',None),'audit':('/audit',None),'enqueue':('/tasks',{'id':a.id or str(uuid.uuid4()),'agent':a.agent,'project':a.project,'instruction':a.text,'replay_safe':a.replay_safe}),'claim':('/claim',{'worker':worker}),'result':('/result',{**auth,'state':a.state,'result':a.text}),'heartbeat':('/heartbeat',auth),'cancel':('/cancel',{'id':a.id})}
    path,body=paths[a.action]; print(json.dumps(call(a.url,token,path,body),ensure_ascii=False,indent=2))
