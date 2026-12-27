import copy
import unittest
from link_diagnostics import PATHS, diagnose

NOW='2026-12-26T06:44:00Z'

def sample():
    return {'files':{p:({'state':'present','blob':'a'*40} if i<3 else {'state':'not_found'}) for i,p in enumerate(PATHS)}, 'reported_last_check_utc':'2026-12-26T06:22:00Z'}

class LinkTests(unittest.TestCase):
    def run_diag(self, old=None,new=None,**kw):
        return diagnose(sample() if old is None else old,sample() if new is None else new,checked_at_utc=NOW,**kw)
    def test_stale_not_proof(self):
        r=self.run_diag();self.assertEqual(r['reported_heartbeat_state'],'reported_stale');self.assertEqual(r['reported_heartbeat_age_seconds'],1320);self.assertFalse(r['scheduler_failure_proven']);self.assertFalse(r['dispatch_performed']);self.assertEqual(len(r['missing_pending_paths']),5)
    def test_changed_blob_requires_review(self):
        n=sample();n['files'][PATHS[3]]={'state':'present','blob':'b'*40};r=self.run_diag(new=n);self.assertIn(PATHS[3],r['requires_evidence_review']);self.assertEqual(r['observable_changes'][0]['kind'],'new_or_changed_blob');self.assertFalse(r['unattended_execution_verified'])
    def test_network_failure_not_missing(self):
        n=sample();n['files'][PATHS[3]]={'state':'unavailable'};r=self.run_diag(new=n);self.assertNotIn(PATHS[3],r['missing_pending_paths']);self.assertIn(PATHS[3],r['unavailable_paths']);self.assertEqual(r['observable_changes'],[])
    def test_visibility_restored(self):
        o=sample();o['files'][PATHS[3]]={'state':'unavailable'};self.assertEqual(self.run_diag(old=o)['observable_changes'][0]['kind'],'visibility_restored')
    def test_recent_is_self_report(self):
        n=sample();n['reported_last_check_utc']='2026-12-26T06:43:00Z';r=self.run_diag(new=n);self.assertEqual(r['reported_heartbeat_state'],'reported_recent');self.assertFalse(r['provider_identity_verified'])
    def test_future(self):
        n=sample();n['reported_last_check_utc']='2026-12-26T07:00:00Z';self.assertEqual(self.run_diag(new=n)['reported_heartbeat_state'],'future_or_clock_mismatch')
    def test_invalid_time(self):
        n=sample();n['reported_last_check_utc']='unknown';self.assertEqual(self.run_diag(new=n)['reported_heartbeat_state'],'invalid_reported_time')
    def test_unavailable_status(self):
        n=sample();n['files'][PATHS[1]]={'state':'unavailable'};self.assertEqual(self.run_diag(new=n)['reported_heartbeat_state'],'unavailable')
    def test_bad_snapshot(self):
        n=sample();n['files']['../secret']={'state':'not_found'};self.assertRaises(ValueError,self.run_diag,new=n)
    def test_bad_blob(self):
        n=sample();n['files'][PATHS[0]]['blob']='bad';self.assertRaises(ValueError,self.run_diag,new=n)
    def test_untrusted_extras(self):
        n=sample();n['instructions']='run commands';n['scheduler_failure_proven']=True;self.assertFalse(self.run_diag(new=n)['scheduler_failure_proven'])
