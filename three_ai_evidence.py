"""Read-only verification of the published three-AI synthetic probe.

Only a trusted supervisor supplies pinned Git blobs, commit IDs and timestamps.
Matching repository content is not independent provider or scheduler attestation.
No credentials, provider calls, uploads, or execution of response content.
"""
from datetime import timedelta
from repo_handshake import parse, blob_sha, utc, HEX32, HEX40, TASK

PROBE_PROTOCOL = 'ai-hub-handshake-v1'
MODELS = {'gemini-3.5-flash-lite', 'gemini-flash-lite-latest'}
SCHEDULE_TRIGGERS = {'scheduled', 'scheduled_ai_hub_check'}


def verify_three_ai(request, response, *, pinned_request_blob, request_commit,
                    response_blob, response_commit, dispatched_at, committed_at,
                    fetched_at, ttl_minutes=60):
    if type(ttl_minutes) is not int or not 1 <= ttl_minutes <= 1440:
        raise ValueError('invalid TTL')
    for raw, digest in ((request, pinned_request_blob), (response, response_blob)):
        if not isinstance(raw, bytes) or not isinstance(digest, str) or not HEX40.fullmatch(digest) or blob_sha(raw) != digest:
            raise ValueError('blob mismatch')
    for commit in (request_commit, response_commit):
        if not isinstance(commit, str) or not HEX40.fullmatch(commit):
            raise ValueError('full commit required')
    if request_commit == response_commit:
        raise ValueError('distinct response commit required')
    q, r = parse(request), parse(response)
    task, nonce = q.get('task_id'), q.get('nonce')
    if not isinstance(task, str) or not TASK.fullmatch(task) or not isinstance(nonce, str) or not HEX32.fullmatch(nonce):
        raise ValueError('invalid task binding')
    if (q.get('protocol'), q.get('type'), q.get('from'), q.get('to'), q.get('response_path')) != (PROBE_PROTOCOL, 'three_ai_scheduled_probe', 'ChatGPT', 'Muse', f'handshake/responses/{task}.json'):
        raise ValueError('wrong request type/path')
    if q.get('synthetic_prompt') != f'Return exactly this nonce and nothing else: {nonce}':
        raise ValueError('non-synthetic prompt')
    if q.get('model_allowlist') != ['gemini-3.5-flash-lite', 'gemini-flash-lite-latest']:
        raise ValueError('unexpected model policy')
    limits = q.get('limits')
    expected_limits = {'max_provider_calls':1, 'requests_per_minute':1, 'requests_per_day':10, 'max_prompt_chars':500, 'free_only':True, 'allow_private_data':False}
    if not isinstance(limits, dict) or any(type(limits.get(k)) is not type(v) or limits[k] != v for k,v in expected_limits.items()):
        raise ValueError('unexpected request limits')
    if r.get('task_id') != task or r.get('nonce') != nonce or r.get('observed_request_commit') != request_commit:
        raise ValueError('response binding mismatch')
    if r.get('protocol', PROBE_PROTOCOL) != PROBE_PROTOCOL or r.get('status', 'success') not in ('success', 'completed', 'received'):
        raise ValueError('response not successful')
    if not isinstance(r.get('responder'), str) or r['responder'] not in ('Muse', 'Muse via Gemini', 'Gemini via Muse custom.gemini connector'):
        raise ValueError('unrecognized responder label')
    trigger = r.get('trigger')
    if not isinstance(trigger,str) or trigger not in SCHEDULE_TRIGGERS:
        raise ValueError('scheduled trigger not reported')
    start, end, commit_time, fetched = map(utc,(dispatched_at, r.get('responded_at_utc'), committed_at, fetched_at))
    observed = utc(r.get('started_at_utc'))
    if not start <= observed <= end <= commit_time <= fetched or end > start + timedelta(minutes=ttl_minutes):
        raise ValueError('time ordering/window invalid')
    e = r.get('evidence')
    if not isinstance(e, dict) or e.get('provider') != 'generativelanguage.googleapis.com' or not isinstance(e.get('model'),str) or e.get('model') not in MODELS or e.get('model_version') != 'gemini-3.5-flash-lite':
        raise ValueError('provider or model mismatch')
    if type(e.get('http_status')) is not int or e['http_status'] != 200 or e.get('response_text') != nonce:
        raise ValueError('provider response mismatch')
    if e.get('free_only') is not True or e.get('paid') is not False or type(e.get('provider_calls')) is not int or e['provider_calls'] != 1:
        raise ValueError('free-only single attempt not reported')
    usage = e.get('usage')
    if not isinstance(usage, dict): raise ValueError('usage missing')
    p,c,t = (usage.get(k) for k in ('prompt_tokens','candidate_tokens','total_tokens'))
    if any(type(x) is not int or x <= 0 for x in (p,c,t)) or t < p+c:
        raise ValueError('usage invalid')
    limitations = r.get('limitations')
    if not isinstance(limitations,list) or not limitations or any(not isinstance(x,str) or not x.strip() for x in limitations):
        raise ValueError('limitations required')
    run_id = r.get('schedule_run_id')
    if run_id is not None and (not isinstance(run_id,str) or not run_id.strip() or len(run_id)>256):
        raise ValueError('invalid reported run id')
    # No externally supplied instructions, raw response text, or unknown keys leave this verifier.
    return {'task_id':task,'request_blob_sha':pinned_request_blob,'response_blob_sha':response_blob,
            'request_commit':request_commit,'response_commit':response_commit,
            'status':'verified_repository_echo_provider_and_schedule_reported',
            'transport_verified':True,'provider_call_independently_verified':False,
            'unattended_execution_verified':False,'real_ai_identity_verified':False,
            'reported_trigger':trigger,'reported_schedule_run_id_present':bool(run_id),
            'reported_model_version':'gemini-3.5-flash-lite','reported_total_tokens':t,
            'reported_provider_calls':1,'reported_free_only':True}
