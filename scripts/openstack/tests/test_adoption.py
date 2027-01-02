import copy
import unittest
from unittest.mock import Mock
from adopt_servers import attributes, compare, PROJECT, SERVERS


class Adoption(unittest.TestCase):
    def test_drift(self):
        # Synthetic inputs, no local evidence required.
        from test_preflight import fixture
        data = fixture()
        from unittest.mock import patch
        data.update(ssd_types=['ssd'], cinder={}, cinder_zones={'az-03':True})
        with patch('adopt_servers.PROJECT', data['project_id']):
            compare(data, data)
            changed = copy.deepcopy(data)
            changed['hosts']['runner']['flavor_id'] = 'different'
            with self.assertRaises(ValueError):
                compare(changed, data)

    def test_importer_boot_policy(self):
        conn = Mock()
        hosts = {}
        servers = {}
        volumes = {}
        for alias, (name, uid) in SERVERS.items():
            hosts[alias] = dict(server_id=uid, boot_volume_id=uid, port_id=uid, root_gb=40)
            servers['/servers/'+uid] = dict(id=uid, name=name, status='ACTIVE', tenant_id=PROJECT,
                key_name=None, config_drive='', **{'os-extended-volumes:volumes_attached':[
                    dict(id=uid, delete_on_termination=True)]})
            volumes[uid] = Mock(project_id=PROJECT, id=uid, volume_image_metadata={'image_id':uid})
        def get(path, microversion):
            self.assertEqual(microversion, '2.3')
            result = Mock()
            result.json.return_value = dict(server=servers[path])
            return result
        conn.compute.get.side_effect = get
        conn.block_storage.get_volume.side_effect = volumes.__getitem__
        self.assertEqual(set(attributes(conn, dict(hosts=hosts))), set(SERVERS))
        for flag in [False, None, 'true']:
            servers['/servers/'+SERVERS['runner'][1]]['os-extended-volumes:volumes_attached'][0]['delete_on_termination'] = flag
            with self.assertRaises(SystemExit):
                attributes(conn, dict(hosts=hosts))


class Preflight(unittest.TestCase):
    def test_full_preflight(self):
        import hashlib
        import json
        import sys
        from contextlib import ExitStack, redirect_stdout
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch
        import adopt_servers as app
        from test_discovery import cloud

        conn, servers = cloud()
        conn.block_storage.availability_zones.return_value = [
            SimpleNamespace(name='az-03', state={'available': True})]
        conn.block_storage.get.return_value.status_code = 200
        report = app.collect(conn)
        quota = conn.compute.get.return_value

        def get(path, **kwargs):
            if path.startswith('/os-quota-sets/'):
                return quota
            self.assertEqual(kwargs, {'microversion': '2.3'})
            uid = path.removeprefix('/servers/')
            vm = servers[uid]
            response = Mock()
            response.json.return_value = {'server': {
                'id': uid, 'name': vm.name, 'tenant_id': vm.project_id,
                'status': vm.status, 'key_name': None, 'config_drive': '',
                'os-extended-volumes:volumes_attached': [
                    dict(vm.attached_volumes[0], delete_on_termination=True)]}}
            return response

        conn.compute.get.side_effect = get
        for vm in servers.values():
            conn.block_storage.get_volume(vm.attached_volumes[0]['id']).volume_image_metadata = {'image_id': vm.id}
        sdk = Mock()
        sdk.connect.return_value = conn
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp)
            raw = json.dumps(report).encode()
            (folder/'report.json').write_bytes(raw)
            app.save(folder/'hosts.json', app.inventory(report, PROJECT))
            app.save(folder/'mapping.json', app.server_mapping(report, PROJECT))
            stack.enter_context(patch.multiple(app, HOME=folder, BASE=folder,
                                                SHA=hashlib.sha256(raw).hexdigest()))
            stack.enter_context(patch.dict(sys.modules, openstack=sdk))
            stack.enter_context(patch.object(sys, 'argv', ['adopt_servers.py']))
            stack.enter_context(patch.object(app.os, 'environ', {'OS_AUTH_URL': 'https://fixture.invalid'}))
            output = stack.enter_context(redirect_stdout(StringIO()))
            tf = stack.enter_context(patch.object(app, 'tf', side_effect=AssertionError))
            ssh = stack.enter_context(patch.object(app.sp, 'check_output'))
            ssh.side_effect = [f'{alias}\n{uid}\n' for alias, (_, uid) in SERVERS.items()]
            app.main()
            self.assertIn('Preflight OK. No imports.', output.getvalue())
            self.assertEqual(ssh.call_count, 3)
            for call, alias in zip(ssh.call_args_list, SERVERS):
                argv = call.args[0]
                self.assertEqual(argv[0], 'ssh')
                self.assertEqual(argv[argv.index('-i') + 1], str(Path.home()/'.ssh/gitlab-key.pem'))
                self.assertIn('-oStrictHostKeyChecking=yes', argv)
                self.assertIn('ubuntu@'+report['hosts'][alias]['floating'], argv)
            ssh.side_effect = ['gitlab\nwrong-uuid\n']
            with self.assertRaises(ValueError):
                app.main()
            tf.assert_not_called()
            self.assertFalse((folder/'adoption').exists())

    def test_safe_name_error(self):
        from unittest.mock import patch
        import adopt_servers as app
        with patch.dict(vars(app), {}):
            del app.Path
            with patch.object(app.sp, 'check_output') as ssh:
                try:
                    app.ssh({})
                except NameError as exc:
                    message = app.diagnostic(exc)
                    self.assertIn('NameError undefined=Path', message)
                    self.assertIn('ssh:', message)
                else:
                    self.fail('Missing Path should fail before SSH')
                ssh.assert_not_called()
        self.assertNotIn('private_fixture', app.diagnostic(
            NameError('private_fixture', name='private_fixture')))


class ImportedPlan(unittest.TestCase):
    def test_imported_network_and_config_drive(self):
        from adopt_servers import TF
        resource = (TF/'adoption.tf.example').read_text().split('resource "openstack_compute_instance_v2"')[1]
        self.assertNotRegex(resource, r'(?m)^\s*config_drive\s*=')
        network = resource.split('network {')[1].split('}')[0]
        self.assertNotRegex(network, r'\bport\s*=')
        self.assertIn('00000065-0000-4000-8000-000000000000', network)
        self.assertIn('local.fixed_addresses[each.key]', network)
        self.assertIn('var.observed_boot[each.key].port == local.adoption[each.key].port', resource)
        self.assertRegex(resource, r'prevent_destroy\s*=\s*true')
        self.assertNotIn('ignore_changes', resource)

    def test_resume_blocks_replacement_without_import(self):
        import adopt_servers as app
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from contextlib import redirect_stdout
        from io import StringIO
        output = StringIO()
        change = dict(address='openstack_compute_instance_v2.existing["gitlab"]',
                      change=dict(actions=['delete','create']),
                      replace_paths=[['config_drive'],['network',0,'port']])
        calls = []

        def terraform(work, command, *args):
            calls.append(command)
            if command == 'plan':
                Path(args[-1].removeprefix('-out=')).touch()
                raise SystemExit(1)

        with TemporaryDirectory() as tmp, patch.object(app, 'state_check'), \
                patch.object(app, 'tf', terraform), redirect_stdout(output), \
                patch.object(app, 'plan_summary', return_value=dict(resource_changes=[change])):
            saved = Path(tmp)/'review.plan'
            saved.write_text('fixture')
            with self.assertRaises(SystemExit):
                app.checked_plan(Path(tmp))
            self.assertEqual(saved.read_text(), 'fixture')
        self.assertEqual(calls, ['validate', 'plan'])
        self.assertIn('network.0.port', output.getvalue())
        self.assertIn('config_drive', output.getvalue())
