import json
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import Mock
from tempfile import TemporaryDirectory
from pathlib import Path

from discover_project import PROJECT, SERVERS, collect
from preflight import inventory
from test_preflight import fixture
from verify_provider import verify
from infrastructure_evidence import Gate, approval, exclusive, require_provider


def cloud():
    data = fixture()
    conn = Mock(current_project_id=PROJECT)
    conn.identity.get_project.return_value = Obj(id=PROJECT, name='portfolio-lab')
    net = conn.network
    net.get_network.return_value = Obj(id=data['network_id'], project_id=PROJECT)
    net.get_subnet.return_value = Obj(id=data['subnet_id'], network_id=data['network_id'],
        project_id=PROJECT, cidr=data['cidr'], gateway_ip=data['gateway'])
    net.get_router.return_value = Obj(id=data['router_id'], project_id=PROJECT)
    groups = {v['id']: Obj(name=k, project_id=PROJECT, security_group_rules=[])
              for k,v in data['groups'].items()}
    net.get_security_group.side_effect = groups.__getitem__
    servers, flavors, ports, ips, volumes = {}, {}, {}, {}, {}
    for alias, (name, uid) in SERVERS.items():
        h = data['hosts'][alias]
        vid, pid = h['boot_volume_id'], h['port_id']
        servers[uid] = Obj(name=name, id=uid, project_id=PROJECT, status='ACTIVE',
            flavor={'id':alias}, availability_zone=h['zone'], attached_volumes=[{'id':vid}])
        flavors[alias] = Obj(id=alias, ram=h['ram_gb']*1024, vcpus=h['vcpu'])
        ports[uid] = [Obj(id=pid, device_id=uid, project_id=PROJECT, is_port_security_enabled=True,
            network_id=h['network_id'], security_group_ids=h['security_groups'],
            fixed_ips=[dict(ip_address=h['private'], subnet_id=h['subnet_id'])])]
        ips[pid] = [Obj(id=h['floating_id'], project_id=PROJECT, port_id=pid,
            fixed_ip_address=h['private'], floating_ip_address=h['floating'], router_id=data['router_id'])]
        volumes[vid] = Obj(id=vid, project_id=PROJECT, size=h['root_gb'], volume_type="ssd", availability_zone="storage-zone",
            status='in-use', is_bootable=True, attachments=[dict(server_id=uid, device='/dev/vda')])
    conn.compute.get_server.side_effect = servers.__getitem__
    conn.compute.get_flavor.side_effect = flavors.__getitem__
    net.ports.side_effect = lambda device_id, project_id: ports[device_id]
    net.ips.side_effect = lambda port_id, project_id: ips[port_id]
    conn.block_storage.get_volume.side_effect = volumes.__getitem__
    conn.block_storage.availability_zones.return_value = [Obj(name="storage-zone", state={"available": True})]
    conn.block_storage.types.return_value = [Obj(id="type-id", name="ssd")]
    for api in (conn.compute, conn.block_storage):
        api.get.return_value.json.return_value = {'quota_set':{
            k:dict(limit=l,in_use=u,reserved=r) for k,l,u,r in
            [('cores',8,8,0),('ram',12288,10240,0),('gigabytes',150,115,2)]}}
    return conn, servers


class Discovery(unittest.TestCase):
    def test_scoped_collection(self):
        conn, servers = cloud()
        data = collect(conn)
        self.assertEqual(data['cinder']['gigabytes']['free'], 33)
        self.assertTrue(data["cinder_zones"]["storage-zone"])
        self.assertEqual(data["hosts"]["gitlab"]["volumes"][0]["cinder_zone"], "storage-zone")
        self.assertEqual(data["ssd_types"], ["type-id"])
        self.assertEqual(set(inventory(data, PROJECT)['all']['hosts']), set(SERVERS))
        servers[SERVERS['runner'][1]].name = 'runner'
        with self.assertRaises(ValueError):
            collect(conn)

    def test_wrong_scope_stops_before_reads(self):
        conn, _ = cloud()
        conn.current_project_id = 'other'
        with self.assertRaises(ValueError):
            collect(conn)
        conn.identity.get_project.assert_not_called()
        conn.compute.get_server.assert_not_called()

    def test_failed_provider_does_not_record(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            with self.assertRaises(Gate):
                verify(home, Mock(side_effect=Gate('validation failed')))
            self.assertFalse((home/'provider.json').exists())

    def test_exclusive_and_stale_inputs(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            with exclusive(home):
                with self.assertRaises(BlockingIOError), exclusive(home):
                    self.fail('lock reused')
            name = 'registry.terraform.io/terraform-provider-openstack/openstack'
            run = Mock(side_effect=[b'', json.dumps(dict(provider_selections={name:'3.6.0'},
                       terraform_version='1.10')), '{"valid":true,"error_count":0}'])
            verify(home, run)
            require_provider(home)
            path = home/'provider.json'
            data = json.loads(path.read_bytes())
            data['inputs'].clear()
            path.write_text(json.dumps(data))
            with self.assertRaises(Gate):
                require_provider(home)

    def test_reject_unsafe_approval(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(approval(home), {})
            path = home/'approval.json'
            path.touch(mode=0o600)
            for data in [{'review':'../other'}, {'discovery':'/tmp/other'},
                         {'plan_sha256':'truncated'}, {'adoption':'../evidence.json'}]:
                path.write_text(json.dumps(data))
                with self.assertRaises(Gate):
                    approval(home)
            path.write_text(json.dumps({'plan_sha256':'1'*64}))
            path.chmod(0o644)
            with self.assertRaises(Gate):
                approval(home)
