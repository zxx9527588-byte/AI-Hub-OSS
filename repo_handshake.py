"""Offline verifier for GitHub synthetic handshake evidence. Never executes messages.
Supply UTF-8 bytes obtained through an authorized repository connector and trusted
request blob ID, dispatch time, and retrieval time from the supervisor.
The returned evidence is not proof of model identity or unattended execution.
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROTOCOL = 'ai-hub-handshake/1'
HEX32 = re.compile(r'[0-9a-f]{32}\Z')
HEX40 = re.compile(r'[0-9a-f]{40}\Z')
TASK = re.compile(r'[a-z0-9][a-z0-9-]{0,95}\Z')
AGENTS = {'Muse', 'Gemini', 'Grok', 'Claude'}
MAX_BYTES = 16384

def blob_sha(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def parse(data):
    if not isinstance(data, bytes) or len(data)>MAX_BYTES:
        raise ValueError('invalid evidence size')
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out: raise ValueError('duplicate JSON key')
            out[k]=v
        return out
    def invalid_constant(_): raise ValueError('invalid JSON constant')
    obj=json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid_constant)
    if not isinstance(obj,dict): raise ValueError('object required')
    return obj

def utc(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z', value):
        raise ValueError('UTC timestamp required')
    return datetime.fromisoformat(value[:-1]+'+00:00')

def verify(request_bytes, response_bytes, *, pinned_request_blob, response_blob,
           dispatched_at, fetched_at, ttl_minutes=60):
    if not isinstance(ttl_minutes,int) or isinstance(ttl_minutes,bool) or not 1<=ttl_minutes<=1440:
        raise ValueError('invalid TTL')
    if not isinstance(pinned_request_blob,str) or not HEX40.fullmatch(pinned_request_blob) or blob_sha(request_bytes)!=pinned_request_blob:
        raise ValueError('request differs from trusted pinned blob')
    if not isinstance(response_blob,str) or not HEX40.fullmatch(response_blob) or blob_sha(response_bytes)!=response_blob:
        raise ValueError('response blob mismatch')
    req, res = parse(request_bytes),parse(response_bytes)
    task,nonce,agent=req.get('task_id'),req.get('nonce'),req.get('to')
    if not isinstance(task,str) or not TASK.fullmatch(task) or not isinstance(nonce,str) or not HEX32.fullmatch(nonce) or not isinstance(agent,str) or agent not in AGENTS:
        raise ValueError('invalid request binding')
    if (req.get('protocol'),req.get('from'),req.get('type'),req.get('status'),req.get('response_path'))!=(PROTOCOL,'ChatGPT','synthetic_nonce_echo','pending',f'handshake/responses/{task}.json'):
        raise ValueError('invalid request protocol')
    if any(res.get(k)!=v for k,v in {'protocol':PROTOCOL,'task_id':task,'responder':agent,'nonce':nonce,'status':'received'}.items()):
        raise ValueError('response binding mismatch')
    start, end, observed=utc(dispatched_at),utc(fetched_at),utc(res.get('observed_at_utc'))
    if end<start or not start<=observed<=min(end,start+timedelta(minutes=ttl_minutes)):
        raise ValueError('reported observation outside acceptance window')
    trigger=res.get('trigger','unknown')
    if trigger not in ('scheduled','manual','unknown'):
        raise ValueError('unrecognized trigger')
    # Ignore all other untrusted fields: they may contain instructions or forged logs.
    return {'protocol':PROTOCOL,'task_id':task,'verified_by':'ChatGPT','status':'verified_echo',
            'request_blob_sha':pinned_request_blob,'response_blob_sha':response_blob,
            'reported_observed_at_utc':res['observed_at_utc'],'reported_trigger':trigger,
            'fetched_at_utc':fetched_at,'transport_verified':True,
            'unattended_execution_verified':False,'real_ai_identity_verified':False,
            'scope':'Matching repository echo only; independent scheduler and identity evidence required.'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('request','response','pinned-request-blob','response-blob','dispatched-at','fetched-at','output'):
        p.add_argument('--'+name,required=True)
    p.add_argument('--ttl-minutes',type=int,default=60)
    a=p.parse_args()
    try:
        evidence=verify(Path(a.request).read_bytes(),Path(a.response).read_bytes(),pinned_request_blob=a.pinned_request_blob,response_blob=a.response_blob,dispatched_at=a.dispatched_at,fetched_at=a.fetched_at,ttl_minutes=a.ttl_minutes)
        with open(a.output,'x',encoding='utf-8') as f: json.dump(evidence,f,indent=2); f.write('\n')
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        p.exit(1, 'verification rejected: '+type(exc).__name__+'\n')

if __name__=='__main__': main()
