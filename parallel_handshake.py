"""Validate one result against a pinned parallel-onboarding manifest; no network or execution."""
from datetime import timedelta
from repo_handshake import parse, blob_sha, utc, HEX32, HEX40, TASK, PROTOCOL

EXPECTED = {'Gemini', 'Claude', 'Grok'}

def verify_parallel(manifest, response, *, pinned_manifest_blob, response_blob,
                    expected_agent, dispatched_at, fetched_at, ttl_minutes=60):
    if type(ttl_minutes) is not int or not 1 <= ttl_minutes <= 1440:
        raise ValueError('invalid TTL')
    for raw, pinned in ((manifest,pinned_manifest_blob),(response,response_blob)):
        if not isinstance(pinned,str) or not HEX40.fullmatch(pinned) or not isinstance(raw,bytes) or blob_sha(raw)!=pinned:
            raise ValueError('blob mismatch')
    m,r = parse(manifest),parse(response)
    if (m.get('type'),m.get('from'),m.get('to')) != ('parallel_onboarding','ChatGPT','Muse'):
        raise ValueError('manifest type mismatch')
    agents=m.get('agents')
    if not isinstance(agents,list) or len(agents)!=3: raise ValueError('invalid roster')
    by_agent={}; ids=set(); nonces=set()
    for row in agents:
        if not isinstance(row,dict): raise ValueError('invalid row')
        a,t,n=row.get('agent'),row.get('task_id'),row.get('nonce')
        if not isinstance(a,str) or a not in EXPECTED or a in by_agent: raise ValueError('invalid agent')
        if not isinstance(t,str) or not TASK.fullmatch(t) or t in ids: raise ValueError('invalid task')
        if not isinstance(n,str) or not HEX32.fullmatch(n) or n in nonces: raise ValueError('invalid nonce')
        if row.get('response_path')!=f'handshake/responses/{t}.json': raise ValueError('invalid path')
        by_agent[a]=row; ids.add(t); nonces.add(n)
    if not isinstance(expected_agent,str) or expected_agent not in by_agent: raise ValueError('unexpected agent')
    q=by_agent[expected_agent]
    # The published batch does not mandate a protocol field; if supplied it must match.
    if r.get('protocol',PROTOCOL)!=PROTOCOL: raise ValueError('protocol mismatch')
    for k,v in {'task_id':q['task_id'],'responder':expected_agent,'nonce':q['nonce']}.items():
        if r.get(k)!=v: raise ValueError('response mismatch')
    if r.get('status','received')!='received': raise ValueError('not a successful echo')
    start,end,observed=utc(dispatched_at),utc(fetched_at),utc(r.get('observed_at_utc'))
    if end<start or not start<=observed<=min(end,start+timedelta(minutes=ttl_minutes)):
        raise ValueError('timestamp outside window')
    trigger=r.get('trigger','unknown')
    if trigger not in ('manual','scheduled','unknown','api','connector'): raise ValueError('invalid trigger')
    return {'task_id':q['task_id'],'responder_label':expected_agent,'manifest_blob_sha':pinned_manifest_blob,
            'response_blob_sha':response_blob,'reported_trigger':trigger,'reported_observed_at_utc':r['observed_at_utc'],
            'transport_verified':True,'real_ai_identity_verified':False,'unattended_execution_verified':False,
            'scope':'Pinned manifest and matching repository echo only; provider evidence must be independently checked.'}
