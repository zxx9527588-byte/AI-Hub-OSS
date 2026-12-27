"""Offline, evidence-preserving review of a corrected repository echo.
A correction only proves the corrected content matches the pinned request.
It never retroactively proves the original echo, model identity or schedule.
No network, execution, or automatic acceptance into the echo ledger.
"""
from repo_handshake import parse, blob_sha, utc, HEX40, HEX32, TASK, PROTOCOL, AGENTS


def verify_correction(request, original, correction, *, request_blob, original_blob,
                      correction_blob, reviewed_at, fetched_at):
    for raw, pin in ((request, request_blob), (original, original_blob),
                     (correction, correction_blob)):
        if not isinstance(raw, bytes) or not isinstance(pin, str) or not HEX40.fullmatch(pin) or blob_sha(raw) != pin:
            raise ValueError('pinned blob mismatch')
    q, old, new = map(parse, (request, original, correction))
    task, nonce, agent = q.get('task_id'), q.get('nonce'), q.get('to')
    if not isinstance(task,str) or not TASK.fullmatch(task) or not isinstance(nonce,str) or not HEX32.fullmatch(nonce) or not isinstance(agent,str) or agent not in AGENTS:
        raise ValueError('invalid request')
    if (q.get('protocol'),q.get('from'),q.get('type'),q.get('status'),q.get('response_path')) != (PROTOCOL,'ChatGPT','synthetic_nonce_echo','pending',f'handshake/responses/{task}.json'):
        raise ValueError('invalid request protocol')
    if old.get('task_id') != task or old.get('responder') != agent:
        raise ValueError('original response belongs to another task')
    expected = {'protocol':PROTOCOL,'task_id':task,'responder':agent,'nonce':nonce,
                'status':'received','original_response_blob':original_blob}
    if any(new.get(k)!=v for k,v in expected.items()):
        raise ValueError('correction binding mismatch')
    if not utc(reviewed_at) <= utc(new.get('corrected_at_utc')) <= utc(fetched_at):
        raise ValueError('correction outside review window')
    trigger = new.get('trigger','unknown')
    if trigger not in ('scheduled','manual','unknown'):
        raise ValueError('invalid reported trigger')
    observed = new.get('observed_at_utc')
    if observed not in (None,'unknown') and utc(observed)>utc(new['corrected_at_utc']):
        raise ValueError('observation after correction')
    return {'task_id':task,'status':'corrected_content_matches','request_blob':request_blob,
            'original_response_blob':original_blob,'correction_blob':correction_blob,
            'reported_trigger':trigger,'reported_observed_at_utc':observed,
            'reported_corrected_at_utc':new['corrected_at_utc'],
            'original_echo_verified':False,'unattended_execution_verified':False,
            'real_ai_identity_verified':False,'eligible_for_original_echo_ledger':False}
