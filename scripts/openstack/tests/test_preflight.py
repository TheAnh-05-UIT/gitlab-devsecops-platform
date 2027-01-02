import unittest
from uuid import uuid4
from preflight import TOPOLOGY, inventory, plan_safe, server_mapping


def uid():
    return str(uuid4())


def fixture():
    project = uid()
    groups = {n: dict(owner=project, id=uid()) for n in
              ['sg-default', 'sg-gitlab', 'sg-build-runner', 'sg-k3s']}
    data = dict(project_id=project, network_id=uid(), subnet_id=uid(), router_id=uid(),
                network_owner=project, subnet_owner=project, router_owner=project,
                cidr=TOPOLOGY['network'], gateway=TOPOLOGY['gateway'], groups=groups, hosts={},
                quota={k: dict(limit=v, used=u) for k,v,u in
                       [('vcpu',8,8), ('ram_gb',12,10), ('volume_gb',150,110)]})
    for name, host in TOPOLOGY['hosts'].items():
        port = uid()
        data['hosts'][name] = dict(host, zone='az-03', network_id=data['network_id'],
            subnet_id=data['subnet_id'], port_id=port, floating_port_id=port, owner=project,
            port_owner=project, floating_owner=project, server_id=uid(), floating_id=uid(),
            security_groups=[groups[g]['id'] for g in ('sg-default',host['role_sg'])],
            flavor_id='2', boot_type='volume', boot_volume_id=uid(), boot_owner=project, data_volumes=[])
    return data


class Preflight(unittest.TestCase):
    def test_valid(self):
        data = fixture()
        result = inventory(data, data['project_id'])
        self.assertEqual(set(result['all']['hosts']), {'gitlab','runner','k3s'})

    def test_mapping_requires_verified_owners_and_unique_ids(self):
        data = fixture()
        project = data['project_id']
        expected = {name: host['server_id'] for name, host in data['hosts'].items()}
        self.assertEqual(server_mapping(data, project), {'approved_servers': expected})
        with self.assertRaises(ValueError):
            server_mapping(data, uid())
        data['hosts']['runner']['port_owner'] = uid()
        with self.assertRaises(ValueError):
            server_mapping(data, project)
        data['hosts']['runner']['port_owner'] = project
        data['hosts']['runner']['server_id'] = expected['gitlab'].replace('-', '')
        with self.assertRaises(ValueError):
            server_mapping(data, project)

    def test_reject_drift(self):
        for key, value in [('port_owner',uid()),('private','127.0.0.1'),('floating_port_id',uid()),
                           ('security_groups',[]),('data_volumes',[uid()]),('boot_volume_id',None)]:
            data = fixture()
            data['hosts']['runner'][key] = value
            with self.assertRaises((ValueError,TypeError)):
                inventory(data, data['project_id'])
        data = fixture()
        data['quota']['volume_gb']['used'] = None
        with self.assertRaises(ValueError):
            inventory(data, data['project_id'])

    def test_noop_only(self):
        changes = [dict(mode='managed', type='openstack_compute_instance_v2', address=name,
                        change=dict(actions=['no-op'])) for name in TOPOLOGY['hosts']]
        plan = dict(format_version='1.2', complete=True, errored=False, resource_changes=changes)
        plan_safe(plan)
        for patch in [dict(complete=False),dict(errored=True),dict(resource_drift=[{}]),
                      dict(resource_changes=[]),dict(resource_changes=changes[:2])]:
            with self.assertRaises(ValueError):
                plan_safe(dict(plan, **patch))
        for actions in [['delete'],['update'],['create'],['delete','create'],['create','delete'],['read']]:
            changes[0]['change']['actions'] = actions
            with self.assertRaises(ValueError):
                plan_safe(plan)
