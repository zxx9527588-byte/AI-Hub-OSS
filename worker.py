"""Polling transport for a locally installed, explicitly approved adapter.
Adapter returns (state, text). Never executes task text as shell commands.
Default demo is intentionally blocked, not a real AI response.
"""
import argparse, importlib, os, time, threading, urllib.error, uuid
from client import call

def demo(task):
    return 'blocked','DEMO ONLY: transport works; real AI adapter not configured.'

def run_once(url,token,worker,adapter):
    answer=call(url,token,'/claim',{'worker':worker})
    task=answer.get('task')
    if task is None: return None
    auth={k:task[k] for k in ('id','worker','lease')}
    # Never restart a potentially side-effecting task after process interruption.
    if answer.get('resume'):
        return call(url,token,'/result',{**auth,'state':'blocked','result':'Existing lease recovered; human review required before re-execution.'})
    stop=threading.Event(); lost=threading.Event()
    def keepalive():
        while not stop.wait(45):
            try: call(url,token,'/heartbeat',auth)
            except Exception: lost.set(); return
    t=threading.Thread(target=keepalive,daemon=True); t.start()
    try:
        safe_task={k:task[k] for k in ('id','project','instruction','agent','replay_safe')}
        state,result=adapter(safe_task)
        if state not in ('completed','blocked') or not isinstance(result,str) or not result.strip() or len(result)>32000:
            state,result='blocked','Adapter returned invalid response; review required.'
    except Exception as e:
        state,result='blocked','Adapter error: '+type(e).__name__
    finally:
        stop.set(); t.join()
    if lost.is_set(): raise RuntimeError('Lease uncertain; result not submitted')
    payload={**auth,'state':state,'result':result}
    for i in range(3):
        try: return call(url,token,'/result',payload)
        except urllib.error.HTTPError as e:
            if e.code<500 or i==2: raise
        except (OSError,TimeoutError):
            if i==2: raise
        time.sleep(1+i)

def main():
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8765');p.add_argument('--adapter',default='demo');p.add_argument('--once',action='store_true');p.add_argument('--interval',type=int,default=30);a=p.parse_args()
    token=os.environ.get('AI_HUB_TOKEN');worker=os.environ.get('AI_HUB_WORKER') or str(uuid.uuid4())
    if not token: p.error('Set AI_HUB_TOKEN privately')
    if a.interval<10: p.error('interval must be >= 10 seconds')
    # Module chosen by operator, never by received task text.
    if a.adapter=='demo': adapter=demo
    else:
        mod,sep,fn=a.adapter.partition(':')
        if not sep: p.error('adapter must be approved module:function')
        adapter=getattr(importlib.import_module(mod),fn)
    while True:
        try:
            r=run_once(a.url,token,worker,adapter)
            if r: print('Task',r['id'],r['state'],flush=True)
        except Exception as e:
            print('Transport stopped this iteration:',type(e).__name__,flush=True)
            if a.once: raise SystemExit(1)
        if a.once: break
        time.sleep(a.interval)
if __name__=='__main__': main()
