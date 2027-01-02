"""Read only the approved project using an inherited OpenRC environment."""
import json
import logging
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from preflight import ROOT, TOPOLOGY, inventory, require, server_mapping

PROJECT = TOPOLOGY['project_id']
SERVERS = {alias: (name, TOPOLOGY['hosts'][alias]['server_id'])
           for alias, name in [('gitlab', 'Gitlab'), ('runner', 'Runner'), ('k3s', 'k3s')]}


def owned(obj):
    require(obj.project_id == PROJECT)
    return obj


def quota(proxy, path):
    response = proxy.get(path)
    response.raise_for_status()
    result = {}
    for key, item in response.json()['quota_set'].items():
        if not isinstance(item, dict):
            continue
        limit, used, reserved = (item[k] for k in ('limit', 'in_use', 'reserved'))
        require(all(type(v) is int for v in (limit, used, reserved)) and min(used, reserved) >= 0)
        result[key] = dict(limit=limit, used=used, reserved=reserved,
                           free=limit-used-reserved if limit >= 0 else None)
    return result


def collect(conn):
    require(conn.current_project_id == PROJECT)
    project = conn.identity.get_project(PROJECT)
    require(project.id == PROJECT and project.name == TOPOLOGY['project_name'])
    report = dict(project_id=PROJECT, observed=datetime.now(timezone.utc).isoformat(),
                  hosts={}, groups={})
    nova, net, cinder = conn.compute, conn.network, conn.block_storage
    for alias, (name, uid) in SERVERS.items():
        vm = owned(nova.get_server(uid))
        require(vm.id == uid and vm.name == name and vm.status == 'ACTIVE')
        flavor = vm.flavor
        if not flavor.get('original_name'):
            flavor = nova.get_flavor(flavor['id'])
        else:
            flavor = nova.find_flavor(flavor['original_name'], ignore_missing=False)
            require(flavor.vcpus == vm.flavor['vcpus'] and flavor.ram == vm.flavor['ram'])
        port, = net.ports(device_id=uid, project_id=PROJECT)
        require(owned(port).device_id == uid and port.is_port_security_enabled)
        fixed, = port.fixed_ips
        fip, = net.ips(port_id=port.id, project_id=PROJECT)
        require(owned(fip).port_id == port.id and fip.fixed_ip_address == fixed['ip_address'])
        network = owned(net.get_network(port.network_id))
        subnet = owned(net.get_subnet(fixed['subnet_id']))
        router = owned(net.get_router(fip.router_id))
        require(subnet.network_id == network.id)
        for key, value in dict(network_id=network.id, subnet_id=subnet.id, router_id=router.id,
                               network_owner=network.project_id, subnet_owner=subnet.project_id,
                               router_owner=router.project_id, cidr=subnet.cidr,
                               gateway=subnet.gateway_ip).items():
            require(report.setdefault(key, value) == value)
        for gid in port.security_group_ids:
            sg = owned(net.get_security_group(gid))
            rules = [{k: r.get(k) for k in ('direction','ethertype','protocol','port_range_min',
                      'port_range_max','remote_ip_prefix','remote_group_id','remote_address_group_id')}
                     for r in sg.security_group_rules]
            require(report['groups'].setdefault(sg.name, dict(id=gid, owner=sg.project_id,
                                                             rules=rules))['id'] == gid)
        volumes = []
        for attachment in vm.attached_volumes:
            vol = owned(cinder.get_volume(attachment['id']))
            link, = vol.attachments
            require(link['server_id'] == uid and vol.status == 'in-use')
            volumes.append(dict(id=vol.id, size=vol.size, device=link['device'],
                                cinder_zone=vol.availability_zone, bootable=vol.is_bootable, volume_type=vol.volume_type))
        boot, = [v for v in volumes if v['device'] == '/dev/vda' and v['bootable']]
        require(flavor.ram % 1024 == 0)
        report['hosts'][alias] = dict(server_id=uid, nova_name=name, owner=vm.project_id,
            zone=vm.availability_zone, flavor_id=flavor.id, vcpu=flavor.vcpus, ram_gb=flavor.ram//1024,
            port_id=port.id, port_owner=port.project_id, private=fixed['ip_address'],
            network_id=network.id, subnet_id=subnet.id, security_groups=port.security_group_ids,
            floating_id=fip.id, floating_port_id=fip.port_id, floating_owner=fip.project_id,
            floating=fip.floating_ip_address, boot_type='volume', boot_owner=PROJECT,
            root_gb=boot['size'], boot_volume_id=boot['id'], volumes=volumes,
            data_volumes=[v['id'] for v in volumes if v != boot])
    report['cinder_zones'] = {z.name: z.state.get('available') for z in cinder.availability_zones()}
    report['ssd_types'] = [t.id for t in cinder.types() if t.name == 'ssd']
    compute = report['nova'] = quota(nova, '/os-quota-sets/'+PROJECT+'/detail')
    storage = report['cinder'] = quota(cinder, '/os-quota-sets/'+PROJECT+'?usage=True')
    require(all(compute['ram'][k] % 1024 == 0 for k in ('limit','used')))
    report['quota'] = dict(vcpu=compute['cores'], volume_gb=storage['gigabytes'],
                           ram_gb={k:compute['ram'][k]//1024 for k in ('limit','used')})
    try:
        result = cinder.get('/backups', params={'limit': 1})
        report['backup_list_http'] = result.status_code
    except Exception:
        report['backup_list_http'] = None
    return report


def save(path, data):
    with path.open('x') as stream:
        json.dump(data, stream, indent=2)


def main():
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    if 'OS_AUTH_URL' not in os.environ:
        sys.exit('BLOCKED: run from the authenticated OpenRC shell')
    import openstack
    conn = openstack.connect(load_yaml_config=False, load_envvars=True)
    from infrastructure_evidence import exclusive, require_provider
    with exclusive():
        require_provider()
        report = collect(conn)
    folder = Path(tempfile.mkdtemp(prefix='discovery-', dir=ROOT/'.git/openstack'))
    save(folder/'report.json', report)
    print('Evidence:', folder)
    hosts = inventory(report, PROJECT)
    save(folder/'mapping.json', server_mapping(report, PROJECT))
    save(folder/'hosts.json', hosts)
    print('Validated discovery. Review evidence before adoption.')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        import traceback
        lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__]
        sys.exit(f'BLOCKED: {type(error).__name__}, collector lines {lines}')
