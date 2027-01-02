"""Đối chiếu báo cáo đã lọc, không truy cập API, SSH hoặc state."""
import argparse
import ipaddress
import json
import sys
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
TOPOLOGY = json.loads((ROOT / 'docs/openstack/topology.json').read_text())


def require(ok):
    if not ok:
        raise ValueError('unverified ownership, mapping or quota')


def identity(value):
    require(isinstance(value,str) and value in (str(UUID(value)), UUID(value).hex) and UUID(value).int != 0)
    return value


def inventory(report, project):
    project = identity(project)
    require(report['project_id'] == project)
    for key in ('network_id', 'subnet_id', 'router_id'):
        identity(report[key])
    require(report['cidr'] == TOPOLOGY['network'] and report['gateway'] == TOPOLOGY['gateway'])
    require(report['network_owner'] == report['subnet_owner'] == report['router_owner'] == project)
    require(set(report['hosts']) == set(TOPOLOGY['hosts']))
    require(set(report['groups']) == {'sg-default', 'sg-gitlab', 'sg-build-runner', 'sg-k3s'})
    groups = {name: identity(group['id']) for name, group in report['groups'].items()}
    require(len({UUID(v) for v in groups.values()}) == 4 and all(g['owner'] == project for g in report['groups'].values()))
    for key, limit in [('vcpu', 8), ('ram_gb', 12), ('volume_gb', 150)]:
        item = report['quota'][key]
        require(item['limit'] == limit and type(item['used']) is int and 0 <= item['used'] <= limit)
    require(report['quota']['vcpu']['used'] == 8 and report['quota']['ram_gb']['used'] >= 10)
    seen, hosts = set(), {}
    for name, expected in TOPOLOGY['hosts'].items():
        item = report['hosts'][name]
        require(all(item[k] == expected[k] for k in ('private','floating','vcpu','ram_gb','root_gb')))
        require(item['zone'] == TOPOLOGY['zone'] and item['network_id'] == report['network_id'])
        require(item['subnet_id'] == report['subnet_id'] and item['floating_port_id'] == item['port_id'])
        require(item['owner'] == item['port_owner'] == item['floating_owner'] == project)
        require(ipaddress.ip_address(item['private']) in ipaddress.ip_network(report['cidr']))
        require(set(item['security_groups']) == {groups['sg-default'], groups[expected['role_sg']]})
        require(isinstance(item['flavor_id'], str) and item['flavor_id'].replace('-', '').isalnum())
        require(item['data_volumes'] == [])
        ids = [item['server_id'], item['port_id'], item['floating_id']]
        if item['boot_type'] == 'volume':
            require(item['boot_owner'] == project)
            ids.append(item['boot_volume_id'])
        else:
            require(item['boot_type'] == 'local' and item['boot_volume_id'] is None)
        for value in ids:
            normalized = UUID(identity(value))
            require(normalized not in seen)
            seen.add(normalized)
        hosts[name] = {'ansible_host': expected['floating'], 'internal_dns_address': expected['private']}
    addresses = {n:h['private'] for n,h in TOPOLOGY['hosts'].items()}
    return {'all': {'vars': {'internal_dns_domain':'devsecops.example',
                             'internal_dns_records':dict(gitlab=addresses['gitlab'],
                              registry=addresses['gitlab'], **{'*.apps':addresses['k3s']}),
                             'ansible_user': 'ubuntu', 'deployment_profile': 'openstack',
                             'ansible_ssh_private_key_file': '~/.ssh/gitlab-key.pem'},
                    'hosts': hosts}}


def server_mapping(report, project):
    """Generate data-source inputs only after validating the complete inventory."""
    inventory(report, project)
    return {'approved_servers': {name: str(UUID(host['server_id']))
                                 for name, host in report['hosts'].items()}}


def plan_safe(plan):
    """Chỉ nhận plan đã lọc, sau import. Không có thao tác tạo hay đổi."""
    require(plan['format_version'].startswith('1.') and plan['errored'] is False
            and plan['complete'] is True and not plan.get('deferred_changes')
            and not plan.get('resource_drift') and not plan.get('action_invocations'))
    changes = plan['resource_changes']
    require(isinstance(changes, list) and len(changes) > 0)
    for item in changes:
        require(item['change']['actions'] == ['no-op'] and not item.get('previous_address')
                and not item['change'].get('importing') and item['type'].startswith('openstack_'))
    servers = [item for item in changes if item['type'] == 'openstack_compute_instance_v2'
               and item['mode'] == 'managed']
    require(len(servers) == 3 and len({item['address'] for item in servers}) == 3)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['inventory', 'mapping', 'plan'])
    parser.add_argument('--project')
    args = parser.parse_args()
    try:
        data = json.load(sys.stdin)
        if args.mode == 'mapping':
            print(json.dumps(server_mapping(data, args.project)))
        elif args.mode == 'inventory':
            print(json.dumps(inventory(data, args.project)))
        else:
            plan_safe(data)
            print('No-op summary only. Verify UUID mapping separately.')
    except (KeyError, ValueError, AttributeError, TypeError):
        sys.exit('BLOCKED: invalid or incomplete sanitized input')
