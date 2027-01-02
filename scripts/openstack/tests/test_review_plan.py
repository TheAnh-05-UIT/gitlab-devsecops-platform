import unittest
from review_plan import check, SERVERS


class ReviewPlan(unittest.TestCase):
    def test_storage_scope(self):
        changes = []
        plan = dict(format_version='1.2', complete=True, errored=False, resource_changes=changes)
        for key, size in [('gitlab', 20), ('k3s', 10)]:
            volume = f'openstack_blockstorage_volume_v3.data["{key}"]'
            for address, fields in [
                (volume, dict(size=size, volume_type='ssd')),
                (f'openstack_compute_volume_attach_v2.data["{key}"]',
                 dict(instance_id=SERVERS[key][1], volume_reference=volume))]:
                changes.append(dict(mode='managed', address=address,
                                    change=dict(actions=['create']), reviewed_fields=fields))
        check('storage', plan)
        for actions in [['delete'], ['update'], ['create', 'delete']]:
            changes[0]['change']['actions'] = actions
            with self.assertRaises(ValueError):
                check('storage', plan)
        changes[0]['change']['actions'] = ['create']
        changes[1]['reviewed_fields']['instance_id'] = SERVERS['runner'][1]
        with self.assertRaises(ValueError):
            check('storage', plan)

    def test_noop_requires_correct_uuid(self):
        changes = [dict(mode='managed', type='openstack_compute_instance_v2',
                        address=f'openstack_compute_instance_v2.existing["{key}"]',
                        change=dict(actions=['no-op']), observed_id=uid)
                   for key, (_, uid) in SERVERS.items()]
        plan = dict(format_version='1.2', complete=True, errored=False, resource_changes=changes)
        check('adoption', plan)
        changes[0]['observed_id'] = changes[1]['observed_id']
        with self.assertRaises(ValueError):
            check('adoption', plan)
