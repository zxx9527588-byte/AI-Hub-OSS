"""Offline formatting helper; does not call models, assert identity, upload or execute instructions.
The actual responding operator must supply truthful observation/trigger fields.
Never use this helper to manufacture another AI's response or provider evidence.
"""
import argparse
import json
from pathlib import Path
from repo_handshake import parse, blob_sha, utc, HEX40, HEX32, TASK, PROTOCOL, AGENTS


def _pinned(raw, pin):
    if not isinstance(raw, bytes) or not isinstance(pin, str) or not HEX40.fullmatch(pin) or blob_sha(raw) != pin:
        raise ValueError('pinned blob mismatch')
    return parse(raw)


def _request(raw, pin, responder):
    q = _pinned(raw, pin)
    t, n = q.get('task_id'), q.get('nonce')
    if not isinstance(t, str) or not TASK.fullmatch(t) or not isinstance(n, str) or not HEX32.fullmatch(n):
        raise ValueError('invalid task or nonce')
    if not isinstance(responder, str) or responder not in AGENTS or q.get('to') != responder:
        raise ValueError('wrong responder')
    if (q.get('protocol'), q.get('from'), q.get('type'), q.get('status'), q.get('response_path')) != (PROTOCOL, 'ChatGPT', 'synthetic_nonce_echo', 'pending', f'handshake/responses/{t}.json'):
        raise ValueError('invalid request protocol')
    return {'protocol': PROTOCOL, 'task_id': t, 'responder': responder, 'nonce': n, 'status': 'received'}


def draft(request, *, request_blob, responder, trigger, observed_at_utc=None,
          original=None, original_blob=None, corrected_at_utc=None):
    result = _request(request, request_blob, responder)
    if trigger not in ('manual', 'scheduled', 'unknown'):
        raise ValueError('invalid trigger')
    result['trigger'] = trigger
    if original is None:
        if original_blob is not None or corrected_at_utc is not None:
            raise ValueError('incomplete correction input')
        utc(observed_at_utc)
        result['observed_at_utc'] = observed_at_utc
        return result
    old = _pinned(original, original_blob)
    if old.get('task_id') != result['task_id'] or old.get('responder') != responder:
        raise ValueError('original belongs to another task')
    corrected = utc(corrected_at_utc)
    if observed_at_utc not in (None, 'unknown') and utc(observed_at_utc) > corrected:
        raise ValueError('original observation after correction')
    result.update(original_response_blob=original_blob, corrected_at_utc=corrected_at_utc,
                  observed_at_utc=observed_at_utc if observed_at_utc is not None else 'unknown')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('request', 'request-blob', 'responder', 'trigger', 'output'):
        p.add_argument('--' + name, required=True)
    for name in ('observed-at-utc', 'original', 'original-blob', 'corrected-at-utc'):
        p.add_argument('--' + name)
    a = p.parse_args()
    try:
        result = draft(Path(a.request).read_bytes(), request_blob=a.request_blob,
                       responder=a.responder, trigger=a.trigger, observed_at_utc=a.observed_at_utc,
                       original=Path(a.original).read_bytes() if a.original else None,
                       original_blob=a.original_blob, corrected_at_utc=a.corrected_at_utc)
        with open(a.output, 'x', encoding='utf-8') as f:
            json.dump(result, f, indent=2); f.write('\n')
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        p.exit(1, 'draft rejected: ' + type(exc).__name__ + '\n')

if __name__ == '__main__':
    main()
