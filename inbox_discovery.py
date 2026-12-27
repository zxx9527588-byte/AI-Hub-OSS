"""Read-only inventory of existing AI-Hub work. No remote calls or dispatch.
A supervisor must independently pin the index and supply repository observations.
An existing output always needs separate evidence validation, never acceptance.
"""
import argparse
import json
import re
from pathlib import Path
from repo_handshake import blob_sha, parse, HEX40, TASK


def inspect(index_bytes, *, pinned_index_blob, source_observations, output_observations, output_evidence=None):
    if not isinstance(index_bytes, bytes) or not isinstance(pinned_index_blob, str) or not HEX40.fullmatch(pinned_index_blob) or blob_sha(index_bytes) != pinned_index_blob:
        raise ValueError('index pin mismatch')
    index = parse(index_bytes)
    if index.get('schema') != 'ai-hub-inbox/1':
        raise ValueError('unsupported index schema')
    entries = index.get('entries')
    if not isinstance(entries, list) or not 1 <= len(entries) <= 32:
        raise ValueError('invalid entry count')
    if not isinstance(source_observations, dict) or not isinstance(output_observations, dict):
        raise ValueError('invalid observations')
    if output_evidence is None:
        output_evidence = {}
    if not isinstance(output_evidence, dict):
        raise ValueError("invalid output evidence")
    seen_ids, seen_outputs = set(), set()
    result = []
    for e in entries:
        if not isinstance(e, dict):
            raise ValueError('invalid entry')
        ident, kind, recipient, source, commit, blob, expected = (e.get(k) for k in ('id','kind','recipient','source_path','source_commit','source_blob','expected_path'))
        if not all(isinstance(v, str) for v in (ident, kind, recipient, source, commit, blob, expected)):
            raise ValueError('invalid entry fields')
        if not TASK.fullmatch(ident) or not HEX40.fullmatch(commit) or not HEX40.fullmatch(blob) or recipient != 'Muse':
            raise ValueError('invalid source binding')
        if kind == 'correction':
            m = re.fullmatch(r'handshake/reviews/([a-z0-9][a-z0-9-]{0,95})-([0-9a-f]{8})\.json', source)
            if not m or ident != m[1]+'-correction' or expected != 'handshake/corrections/'+m[1]+'-'+m[2]+'.json':
                raise ValueError('invalid correction path')
        elif kind == 'onboarding_status':
            if not re.fullmatch(r'parallel-onboarding-\d{8}', ident) or source != f'coordination/requests/{ident}.json' or expected != 'coordination/parallel-onboarding-status.json':
                raise ValueError('invalid onboarding path')
        elif kind == 'handshake':
            if source != f'handshake/requests/{ident}.json' or expected != f'handshake/responses/{ident}.json':
                raise ValueError('invalid handshake path')
        else:
            raise ValueError('unsupported work kind')
        if ident in seen_ids or expected in seen_outputs:
            raise ValueError('duplicate index entry')
        seen_ids.add(ident); seen_outputs.add(expected)
        source_observed = source_observations.get(source)
        if source_observed is not None and (not isinstance(source_observed, str) or not HEX40.fullmatch(source_observed)):
            raise ValueError('invalid source observation')
        observed = output_observations.get(expected, 'unavailable')
        if observed not in ('present', 'not_found', 'unavailable'):
            raise ValueError('invalid output observation')
        if source_observed != blob:
            state = 'source_unverified'
        elif observed == 'present':
            state = 'requires_evidence_review'
        elif observed == 'not_found':
            state = 'awaiting_output'
        else:
            state = 'output_unavailable'
        # Only a supervisor-supplied, blob-checked observation can refine a present file.
        # Never use status or free-text notes as execution authorization.
        if state == 'requires_evidence_review' and kind == 'handshake' and expected in output_evidence:
            state = classify_handshake(output_evidence[expected], ident, recipient)
        result.append({'id':ident,'kind':kind,'recipient':recipient,'source_path':source,'source_commit':commit,'source_blob':blob,'expected_path':expected,'state':state,'accepted':False,'dispatch_allowed':False,'retry_allowed':False})
    return {'schema':'ai-hub-inbox-inventory/1','index_blob':pinned_index_blob,'entries':result,'dispatch_performed':False,'provider_identity_verified':False,'unattended_execution_verified':False}


def classify_handshake(observation, task, recipient):
    """Classify evidence, not work authorization. Never authorize a retry."""
    if not isinstance(observation, dict):
        return 'invalid_output_evidence'
    content, digest = observation.get('content'), observation.get('blob')
    if not isinstance(content, str) or not isinstance(digest, str) or not HEX40.fullmatch(digest):
        return 'invalid_output_evidence'
    try:
        raw = content.encode('utf-8')
        if blob_sha(raw) != digest:
            return 'invalid_output_evidence'
        r = parse(raw)
    except (ValueError, TypeError, RecursionError):
        return 'invalid_output_evidence'
    if r.get('task_id') != task or r.get('responder') != recipient:
        return 'output_binding_mismatch'
    if r.get('status') == 'claimed':
        calls = r.get('provider_calls_made')
        if type(calls) is int and calls == 0:
            return 'claimed_zero_calls_reported_review_required'
        return 'claimed_attempt_unknown_or_nonzero_hold'
    if r.get('status') in ('blocked', 'failed', 'error', 'awaiting_approval'):
        return 'reported_blocker_review_required'
    return 'requires_evidence_review'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index', required=True)
    p.add_argument('--pinned-index-blob', required=True)
    p.add_argument('--observations', required=True)
    a = p.parse_args()
    try:
        obs = parse(Path(a.observations).read_bytes())
        report = inspect(Path(a.index).read_bytes(), pinned_index_blob=a.pinned_index_blob, source_observations=obs['source_observations'], output_observations=obs['output_observations'], output_evidence=obs.get('output_evidence'))
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        p.exit(1, 'inventory rejected: '+type(exc).__name__+'\n')


if __name__ == '__main__':
    main()
