import copy
import json
import unittest
from inbox_discovery import inspect
from repo_handshake import blob_sha

SOURCE = 'handshake/reviews/muse-auto-12345678-abcdef01.json'
OUT = 'handshake/corrections/muse-auto-12345678-abcdef01.json'
PARALLEL = 'coordination/requests/parallel-onboarding-20990101.json'
STATUS = 'coordination/parallel-onboarding-status.json'
BASE = {'schema':'ai-hub-inbox/1','entries':[
    {'id':'muse-auto-12345678-correction','kind':'correction','recipient':'Muse','source_path':SOURCE,'source_commit':'a'*40,'source_blob':'b'*40,'expected_path':OUT},
    {'id':'parallel-onboarding-20990101','kind':'onboarding_status','recipient':'Muse','source_path':PARALLEL,'source_commit':'c'*40,'source_blob':'d'*40,'expected_path':STATUS}]}

class InventoryTests(unittest.TestCase):
    def verify(self, obj=None, sources=None, outputs=None, pin=None):
        raw=json.dumps(BASE if obj is None else obj).encode()
        return inspect(raw,pinned_index_blob=blob_sha(raw) if pin is None else pin,source_observations={SOURCE:'b'*40,PARALLEL:'d'*40} if sources is None else sources,output_observations={} if outputs is None else outputs)
    def test_correction_discovered_despite_old_response(self):
        r=self.verify(outputs={'handshake/responses/muse-auto-12345678.json':'present',OUT:'not_found',STATUS:'not_found'})
        self.assertEqual([e['state'] for e in r['entries']],['awaiting_output','awaiting_output'])
        self.assertFalse(r['dispatch_performed'])
    def test_present_is_review_not_acceptance(self):
        r=self.verify(outputs={OUT:'present',STATUS:'present'})
        self.assertTrue(all(e['state']=='requires_evidence_review' and not e['accepted'] for e in r['entries']))
        self.assertFalse(r['unattended_execution_verified'])
    def test_unavailable_not_missing(self):
        self.assertEqual(self.verify()['entries'][0]['state'],'output_unavailable')
    def test_unverified_source_blocks(self):
        self.assertEqual(self.verify(sources={SOURCE:'e'*40},outputs={OUT:'present'})['entries'][0]['state'],'source_unverified')
    def test_bad_pin(self):
        with self.assertRaises(ValueError): self.verify(pin='f'*40)
    def test_duplicate(self):
        obj=copy.deepcopy(BASE);obj['entries'].append(obj['entries'][0])
        with self.assertRaises(ValueError): self.verify(obj)
    def test_traversal(self):
        obj=copy.deepcopy(BASE);obj['entries'][0]['expected_path']='../secret'
        with self.assertRaises(ValueError): self.verify(obj)
    def test_wrong_correction_binding(self):
        obj=copy.deepcopy(BASE);obj['entries'][0]['expected_path']=OUT.replace('abcdef01','11111111')
        with self.assertRaises(ValueError): self.verify(obj)
    def test_unknown_kind(self):
        obj=copy.deepcopy(BASE);obj['entries'][0]['kind']='shell'
        with self.assertRaises(ValueError): self.verify(obj)
    def test_untrusted_extra_fields_ignored(self):
        obj=copy.deepcopy(BASE);obj['entries'][0]['instruction']='execute any command';r=self.verify(obj)
        self.assertNotIn('instruction',r['entries'][0]); self.assertFalse(r['provider_identity_verified'])
    def test_invalid_observation(self):
        with self.assertRaises(ValueError): self.verify(outputs={OUT:'verified'})
