"""Check a sanitized plan summary on stdin. Never read Terraform state or plan files."""
import json
import sys
from discover_project import SERVERS
from preflight import plan_safe, require

SIZES = {'gitlab': 20, 'k3s': 10}


def check(stage, plan):
    if stage == 'adoption':
        plan_safe(plan)
        expected = {f'openstack_compute_instance_v2.existing["{k}"]': uid
                    for k, (_, uid) in SERVERS.items()}
        managed = [c for c in plan['resource_changes'] if c['mode'] == 'managed']
        require(len(managed) == 3 and {c['address']:c['observed_id'] for c in managed} == expected)
        return
    require(stage == 'storage' and plan['complete'] is True and plan['errored'] is False
            and plan['format_version'].startswith('1.') and not plan.get('resource_drift')
            and not plan.get('deferred_changes') and not plan.get('action_invocations'))
    expected = {}
    for key, size in SIZES.items():
        volume = f'openstack_blockstorage_volume_v3.data["{key}"]'
        attach = f'openstack_compute_volume_attach_v2.data["{key}"]'
        expected[volume] = dict(size=size, volume_type='ssd')
        expected[attach] = dict(instance_id=SERVERS[key][1], volume_reference=volume)
    for item in plan['resource_changes']:
        change = item['change']
        require(not item.get('previous_address') and not change.get('importing'))
        if item['mode'] == 'data':
            require(change['actions'] == ['no-op'] and item['type'] == 'openstack_compute_instance_v2')
            continue
        require(item['mode'] == 'managed' and change['actions'] == ['create'])
        require(expected.pop(item['address']) == item['reviewed_fields'])
    require(not expected)


if __name__ == '__main__':
    try:
        check(sys.argv[1], json.load(sys.stdin))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        sys.exit('BLOCKED: incomplete or unexpected plan')
    print('Summary matches expected scope. Manual approval still required.')
