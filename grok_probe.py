"""Offline verification of the isolated Grok synthetic routine probe.
Content matches are not independently attested execution or billing evidence.
Never executes, dispatches, retries or interprets free-form instructions.
"""
from datetime import timedelta
from repo_handshake import parse, blob_sha, utc, HEX32, HEX40
import re


def verify(request, response, *, request_blob, response_blob, dispatched_at, committed_at, fetched_at):
    for raw, digest in ((request, request_blob), (response, response_blob)):
        if not isinstance(raw, bytes) or not isinstance(digest, str) or not HEX40.fullmatch(digest) or blob_sha(raw) != digest:
            raise ValueError('blob mismatch')
    q, r = parse(request), parse(response)
    task, nonce = q.get('task_id'), q.get('nonce')
    if not isinstance(task, str) or not re.fullmatch(r'grok-auto-[0-9a-f]{8}', task) or not isinstance(nonce, str) or not HEX32.fullmatch(nonce) or task[10:] != nonce[:8]:
        raise ValueError('task binding')
    if set(q) != {'schema','task_id','recipient','nonce','operation','values','expected_response_path'} or (q['schema'],q['recipient'],q['operation'],q['expected_response_path']) != ('ai-hub-grok-probe/1','Grok','synthetic_summary',f'coordination/grok/responses/{task}.json'):
        raise ValueError('request policy')
    values = q['values']
    if not isinstance(values,list) or not 1 <= len(values) <= 16 or any(type(v) is not int or abs(v)>1000 for v in values):
        raise ValueError('invalid synthetic values')
    if (r.get('schema'),r.get('task_id'),r.get('nonce'),r.get('responder'),r.get('status'),r.get('request_blob_sha')) != ('ai-hub-grok-probe/1',task,nonce,'Grok','completed',request_blob):
        raise ValueError('response binding')
    if type(r.get('sum')) is not int or r['sum'] != sum(values) or type(r.get('mean')) not in (int,float) or r['mean'] != sum(values)/len(values):
        raise ValueError('wrong analysis')
    if r.get('trigger') not in ('manual','scheduled','event') or r.get('extra_paid_usage') is not False:
        raise ValueError('trigger or cost report absent')
    start, observed, commit, fetched = map(utc,(dispatched_at,r.get('observed_at_utc'),committed_at,fetched_at))
    if not start <= observed <= commit <= fetched or observed > start+timedelta(days=1):
        raise ValueError('outside acceptance window')
    return {'task_id':task,'status':'repository_content_verified','reported_trigger':r['trigger'], 'provider_identity_verified':False,'unattended_execution_verified':False,'billing_independently_verified':False,'dispatch_allowed':False,'retry_allowed':False}
