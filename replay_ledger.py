"""Local supervisor evidence ledger. No execution or provider trust.
Only accepts strictly validated echoes via repository verifier. A unique task can
be accepted once; identical retries are idempotent, conflicting ones rejected.
This local SQLite ledger is not a tamper-proof or distributed trust anchor.
"""
import json
import sqlite3
from contextlib import closing
from repo_handshake import verify
from parallel_handshake import verify_parallel
from three_ai_evidence import verify_three_ai

class Ledger:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS echoes(task_id TEXT PRIMARY KEY, request_blob TEXT NOT NULL, response_blob TEXT NOT NULL UNIQUE, evidence TEXT NOT NULL)')

    def accept(self, request, response, *, parallel=False, three_ai=False, **trusted):
        """Validate before storing; caller supplies pinned blob and time bounds."""
        if parallel and three_ai: raise ValueError('ambiguous evidence type')
        ev = (verify_three_ai if three_ai else verify_parallel if parallel else verify)(request, response, **trusted)
        task = ev['task_id']
        req = ev.get('request_blob_sha', ev.get('manifest_blob_sha'))
        res = ev['response_blob_sha']
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT request_blob,response_blob,evidence FROM echoes WHERE task_id=?',(task,)).fetchone()
            if old:
                if old[:2] != (req,res): raise ValueError('conflicting accepted echo')
                return json.loads(old[2]), False
            if db.execute('SELECT 1 FROM echoes WHERE response_blob=?',(res,)).fetchone():
                raise ValueError('response blob replay')
            db.execute('INSERT INTO echoes VALUES(?,?,?,?)',(task,req,res,json.dumps(ev,sort_keys=True)))
            return ev, True
