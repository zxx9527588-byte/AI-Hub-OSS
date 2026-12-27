"""Offline local SQLite backup/restore for AI-Hub. Never copies tokens or deploys.
Restore only into a NEW directory; old in-flight leases are blocked before use.
"""
import argparse, hashlib, os, sqlite3, time
from pathlib import Path
from contextlib import closing

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def snapshot(source,destination):
    source=Path(source).resolve(); dest=Path(destination)
    if not source.is_file(): raise ValueError('Missing source database')
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Integrity check failed')
    except Exception:
        dest.unlink(missing_ok=True);raise
    return sha256(dest)

def restore(source,dest_dir,expected):
    source=Path(source); dest_dir=Path(dest_dir)
    if sha256(source)!=expected:raise ValueError('Backup hash mismatch')
    dest_dir.mkdir(mode=0o700,exist_ok=False)
    dest=dest_dir/'queue.sqlite3'
    snapshot(source,dest)
    # Reject source replacement between verification and copy by verifying again.
    if sha256(source)!=expected:raise ValueError('Backup changed during restore; quarantine new directory')
    with closing(sqlite3.connect(dest)) as db, db:
        db.execute('BEGIN IMMEDIATE');now=time.time()
        rows=db.execute("SELECT id FROM tasks WHERE state='claimed'").fetchall()
        db.execute("UPDATE tasks SET state='blocked',result='Restored lease requires review',worker=NULL,lease=NULL,lease_until=NULL,finished=? WHERE state='claimed'",(now,))
        db.executemany("INSERT INTO audit(at,actor,action,task) VALUES(?,'system','restore_blocked',?)",[(now,r[0]) for r in rows])
    return {'blocked_leases':len(rows),'database_sha256':sha256(dest),'tokens_restored':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True);a=s.add_parser('backup');a.add_argument('source');a.add_argument('destination');a=s.add_parser('restore');a.add_argument('source');a.add_argument('destination_directory');a.add_argument('sha256');a=p.parse_args()
    print(snapshot(a.source,a.destination) if a.cmd=='backup' else restore(a.source,a.destination_directory,a.sha256))
