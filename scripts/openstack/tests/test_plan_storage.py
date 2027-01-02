import json
import unittest
from copy import deepcopy
from unittest.mock import patch
import plan_storage as storage


class StoragePlan(unittest.TestCase):
    def test_quota(self):
        q = {key:dict(limit=-1) for key in ('gigabytes_ssd','volumes_ssd','per_volume_gigabytes')}
        q.update(gigabytes=dict(limit=150,used=110,reserved=0,free=40),
                 volumes=dict(limit=-1,used=3))
        storage.verify_quota(q)
        for key, limit in [('gigabytes_ssd',39), ('volumes_ssd',1), ('per_volume_gigabytes',19)]:
            with self.assertRaises(ValueError):
                storage.verify_quota(dict(q, **{key:dict(limit=limit,used=0,reserved=0)}))
        q['gigabytes']['reserved'] = 1
        with self.assertRaises(ValueError):
            storage.verify_quota(q)

    def test_saved_plan_filter(self):
        for name, sha in storage.INPUTS.items():
            self.assertEqual(storage.digest(storage.SOURCE/name), sha)
        changes = []
        plan = dict(format_version='1.2', complete=True, errored=False, resource_changes=changes)
        for alias in ('gitlab','k3s'):
            for kind, fields in [
                ('openstack_blockstorage_volume_v3', dict(name=storage.NAMES[alias],
                  availability_zone='az-03', size=storage.SIZES[alias], volume_type='ssd')),
                ('openstack_compute_volume_attach_v2', dict(instance_id=storage.SERVERS[alias][1]))]:
                changes.append(dict(type=kind, address=f'{kind}.data["{alias}"]', index=alias,
                    mode='managed', change=dict(actions=['create'], after=fields,
                    after_unknown={'volume_id':True} if 'instance_id' in fields else {})))
        original = storage.sp.Popen

        def filtered(data):
            def fixture(*args, **kwargs):
                return original(['printf','%s',json.dumps(data)],stdout=storage.sp.PIPE)
            with patch.object(storage.sp, 'Popen', side_effect=lambda cmd, **kw:
                              fixture() if cmd[0]=='terraform' else original(cmd, **kw)):
                return storage.review('offline.plan')

        self.assertEqual(len(filtered(plan)['resource_changes']),4)
        for idx, change in [(0,dict(actions=['update'])),(1,dict(after_unknown={})),
                            (2,dict(after=dict(changes[2]['change']['after'],availability_zone='az-02'))),
                            (3,dict(after=dict(instance_id=storage.SERVERS['runner'][1])))]:
            bad = deepcopy(plan)
            bad['resource_changes'][idx]['change'].update(change)
            with self.assertRaises(ValueError):
                filtered(bad)
