"""Read-only comparison of supervisor-recorded GitHub observations.
No scheduler/provider access, dispatch, retries, or external commands.
Reported heartbeat is untrusted; stale/missing is not proof of scheduler failure.
"""
import argparse
import json
from pathlib import Path
from repo_handshake import HEX40, parse, utc

PATHS = (
    'AI_HUB_INBOX.json',
    'muse-status.json',
    'handshake/responses/muse-auto-12345678.json',
    'handshake/corrections/muse-auto-12345678-abcdef01.json',
    'coordination/parallel-onboarding-status.json',
    'handshake/responses/onboard-gemini-11111111.json',
    'handshake/responses/onboard-grok-22222222.json',
    'handshake/responses/onboard-claude-33333333.json',
)

def _observations(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError('snapshot object required')
    files = snapshot.get('files')
    if not isinstance(files, dict) or set(files) != set(PATHS):
        raise ValueError('complete fixed path set required')
    normalized = {}
    for path in PATHS:
        item = files[path]
        if not isinstance(item, dict):
            raise ValueError('invalid file observation')
        state, blob = item.get('state'), item.get('blob')
        if state not in ('present', 'not_found', 'unavailable'):
            raise ValueError('unknown observation state')
        if state == 'present':
            if not isinstance(blob, str) or not HEX40.fullmatch(blob):
                raise ValueError('present file requires blob')
        elif blob is not None:
            raise ValueError('unexpected blob')
        normalized[path] = (state, blob)
    return normalized


def diagnose(previous, current, *, checked_at_utc, stale_after_minutes=15):
    if type(stale_after_minutes) is not int or not 5 <= stale_after_minutes <= 1440:
        raise ValueError('invalid stale threshold')
    now = utc(checked_at_utc)
    old, new = _observations(previous), _observations(current)
    changes, missing, unavailable, review = [], [], [], []
    for path in PATHS:
        before, after = old[path], new[path]
        if after[0] == 'unavailable':
            unavailable.append(path)
            continue
        if before[0] == 'unavailable':
            changes.append({'path': path, 'kind': 'visibility_restored'})
        elif before != after:
            changes.append({'path': path, 'kind': 'new_or_changed_blob' if after[0] == 'present' else 'not_found_now'})
        if path in PATHS[3:]:
            if after[0] == 'not_found':
                missing.append(path)
            elif after[0] == 'present':
                review.append(path)
    reported = current.get('reported_last_check_utc')
    age = None
    if new['muse-status.json'][0] != 'present' or reported is None:
        heartbeat = 'unavailable'
    else:
        try:
            age = (now - utc(reported)).total_seconds()
            heartbeat = ('future_or_clock_mismatch' if age < 0 else
                         'reported_stale' if age >= stale_after_minutes * 60 else 'reported_recent')
        except (ValueError, TypeError, OverflowError):
            heartbeat = 'invalid_reported_time'
    # Neither an unchanged Git blob nor a recent self-report establishes what the scheduler did.
    return {'schema':'ai-hub-link-diagnostics/1','checked_at_utc':checked_at_utc,
            'reported_heartbeat_state':heartbeat,'reported_heartbeat_age_seconds':age,
            'stale_after_minutes':stale_after_minutes,'observable_changes':changes,
            'missing_pending_paths':missing,'unavailable_paths':unavailable,
            'requires_evidence_review':review,
            'suggested_check':'inspect_existing_scheduler_run_and_inbox_access' if missing and heartbeat == 'reported_stale' else 'review_available_evidence',
            'scheduler_failure_proven':False,'unattended_execution_verified':False,
            'provider_identity_verified':False,'dispatch_performed':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('previous','current','checked-at-utc'):
        p.add_argument('--'+name,required=True)
    p.add_argument('--stale-after-minutes',type=int,default=15)
    a=p.parse_args()
    try:
        print(json.dumps(diagnose(parse(Path(a.previous).read_bytes()),parse(Path(a.current).read_bytes()), checked_at_utc=a.checked_at_utc,stale_after_minutes=a.stale_after_minutes),indent=2))
    except (OSError,ValueError,TypeError,RecursionError) as exc:
        p.exit(1,'diagnostic rejected: '+type(exc).__name__+'\n')

if __name__=='__main__': main()
