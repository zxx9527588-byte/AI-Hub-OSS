import tempfile,unittest,uuid,sqlite3
from pathlib import Path
from contextlib import closing
from backup import snapshot,restore,sha256
from hub import init,Broker
class Backup(unittest.TestCase):
    def test_snapshot_restore_and_block_lease(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);init(root/'original');broker=Broker(root/'original');tid=str(uuid.uuid4());broker.handle('chatgpt','POST','/tasks',{'id':tid,'agent':'muse','project':'AI-Hub','instruction':'synthetic'});broker.handle('muse','POST','/claim',{'worker':'w'})
            dest=root/'backup.sqlite3';h=snapshot(root/'original'/'queue.sqlite3',dest);self.assertEqual(h,sha256(dest));self.assertEqual(dest.stat().st_mode&0o777,0o600)
            r=restore(dest,root/'restored',h);self.assertEqual(r['blocked_leases'],1);self.assertFalse((root/'restored'/'tokens.json').exists())
            with closing(sqlite3.connect(root/'restored'/'queue.sqlite3')) as db:
                self.assertEqual(db.execute('SELECT state,lease FROM tasks').fetchone(),('blocked',None));self.assertEqual(db.execute('SELECT action FROM audit ORDER BY seq DESC LIMIT 1').fetchone()[0],'restore_blocked')
            with closing(sqlite3.connect(root/'original'/'queue.sqlite3')) as db:self.assertEqual(db.execute('SELECT state FROM tasks').fetchone()[0],'claimed')
            with self.assertRaises(FileExistsError):restore(dest,root/'restored',h)
    def test_bad_hash_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);init(root/'original');Broker(root/'original');dest=root/'backup.sqlite3';snapshot(root/'original'/'queue.sqlite3',dest)
            with self.assertRaises(ValueError):restore(dest,root/'bad','0'*64)
            self.assertFalse((root/'bad').exists())
            with self.assertRaises(FileExistsError):snapshot(root/'original'/'queue.sqlite3',dest)
