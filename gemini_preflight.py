"""Local operator-attested guard; never checks billing remotely or reveals secrets.
One attempted synthetic nonce per durable ledger, including uncertain failures.
The operator must independently verify that the key belongs to a free-only project.
"""
from contextlib import closing
import datetime as dt
import os
import re
import sqlite3


def check(env=None, now=None):
    env = os.environ if env is None else env
    now = dt.datetime.now(dt.timezone.utc) if now is None else now
    reasons = []
    if env.get('GEMINI_FREE_TIER_VERIFIED') != 'yes' or env.get('GEMINI_BILLING_DISABLED') != 'yes':
        reasons.append('free_project_attestation_missing')
    if not env.get('GEMINI_API_KEY'):
        reasons.append('secret_missing')
    if not re.fullmatch(r'gemini-[a-z0-9.-]{1,80}', env.get('GEMINI_MODEL','')):
        reasons.append('model_missing_or_invalid')
    if not env.get('GEMINI_ATTEMPT_LEDGER') or not os.path.isabs(env['GEMINI_ATTEMPT_LEDGER']):
        reasons.append('absolute_durable_ledger_required')
    try:
        verified = dt.datetime.strptime(env.get('GEMINI_VERIFIED_AT_UTC',''),'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
        if not 0 <= (now-verified).total_seconds() <= 86400:
            reasons.append('attestation_stale_or_future')
    except (ValueError,TypeError):
        reasons.append('attestation_time_invalid')
    return {'ready_for_single_attempt':not reasons,'blockers':reasons,
            'billing_independently_verified':False,'provider_called':False}


def reserve(nonce, path):
    """Atomic insert before any outbound attempt; never reset automatically."""
    if not re.fullmatch(r'[a-f0-9]{32}',nonce) or not os.path.isabs(path):
        return False
    try:
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS gemini_attempts (nonce TEXT PRIMARY KEY)')
            cur=db.execute('INSERT OR IGNORE INTO gemini_attempts VALUES (?)',(nonce,))
            return cur.rowcount == 1
    except (sqlite3.Error,OSError):
        return False

if __name__=='__main__':
    import json
    print(json.dumps(check(),indent=2))
