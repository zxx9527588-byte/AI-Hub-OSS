"""Independent supervisor-side handshake. No model calls, no deployment.
A matched nonce proves a credential holder returned a challenge, not model identity.
The operator must independently verify provider execution logs for real-AI acceptance.
"""
import argparse, json, os, secrets, time, uuid
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from client import call

PROJECT = 'AI-Hub-Handshake'
AGENTS = ('muse', 'gemini', 'grok', 'claude')
TTL = 900

def new_challenge(agent, clock=time.time):
    if agent not in AGENTS: raise ValueError('Unsupported agent')
    return {'id': str(uuid.uuid4()), 'agent': agent, 'nonce': secrets.token_hex(16), 'issued': clock()}

def task(c):
    return {'id':c['id'], 'agent':c['agent'], 'project':PROJECT,
            'instruction':'RETURN_NONCE '+c['nonce'], 'replay_safe':False}

def pages(base, token, path='/tasks', transport=call, limit=200):
    cursor=None; seen=set()
    for _ in range(limit):
        r=transport(base, token, path+('?' + urlencode({'after':cursor}) if cursor is not None else ''))
        rows=r['tasks' if path=='/tasks' else 'events']
        if not isinstance(rows,list): raise ValueError('Invalid page')
        yield from rows
        cursor=r.get('next_cursor')
        if cursor is None: return
        if not isinstance(cursor,(int,str)) or cursor in seen: raise ValueError('Repeated/invalid cursor')
        seen.add(cursor)
    raise ValueError('Pagination limit exceeded')

def verify(c, row, clock=time.time):
    result={'id':c['id'],'agent':c['agent'],'transport_verified':False,'real_ai_verified':False}
    def reject(reason): return {**result,'reason':reason}
    if not 0 <= clock()-c['issued'] <= TTL: return reject('Challenge expired or invalid clock')
    if not isinstance(row,dict) or any(row.get(k)!=v for k,v in task(c).items() if k!='replay_safe'): return reject('Task binding mismatch')
    if row.get('state')!='completed': return reject('Not completed')
    finished=row.get('finished')
    if type(finished) not in (int,float) or not c['issued'] <= finished <= min(clock()+5,c['issued']+TTL): return reject('Invalid completion time')
    value=row.get('result')
    if not isinstance(value,str):return reject('Invalid response')
    if value!=c['nonce']:
        try: obj=json.loads(value)
        except (ValueError,TypeError): return reject('Nonce mismatch')
        if not isinstance(obj,dict) or obj.get('nonce')!=c['nonce']:return reject('Nonce mismatch')
    return {**result,'transport_verified':True,'reason':'Authenticated queue response matched nonce; independent provider execution evidence still required'}

def record(path,data):
    # Exclusive creation: never overwrite evidence or expose credentials.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f: json.dump(data,f,indent=2);f.write('\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['issue','verify']);p.add_argument('--url',required=True);p.add_argument('--agent',choices=AGENTS);p.add_argument('--challenge',required=True);p.add_argument('--evidence');a=p.parse_args()
    token=os.environ.get('AI_HUB_TOKEN');u=urlsplit(a.url)
    if not token:p.error('Set supervisor AI_HUB_TOKEN privately')
    if u.scheme!='https' and u.hostname not in ('127.0.0.1','localhost','::1'):p.error('HTTPS required')
    if a.action=='issue':
        if not a.agent:p.error('--agent required')
        c=new_challenge(a.agent);record(a.challenge,c)
        # Saved before network send so ambiguous timeout can be inspected rather than creating a duplicate.
        print(json.dumps(call(a.url,token,'/tasks',task(c))))
    else:
        c=json.loads(Path(a.challenge).read_text());rows=[r for r in pages(a.url,token) if r['id']==c['id']]
        r=verify(c,rows[0] if len(rows)==1 else None);print(json.dumps(r,indent=2))
        if a.evidence:record(a.evidence,r)
        return 0 if r['transport_verified'] else 1
    return 0
if __name__=='__main__':raise SystemExit(main())
