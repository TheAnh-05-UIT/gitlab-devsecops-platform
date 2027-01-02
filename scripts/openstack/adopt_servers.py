"""One-time, project-bound import only. Run with the OpenStack CLI's Python."""
import argparse
from infrastructure_evidence import approval, exclusive, require_provider
import hashlib
import json
import logging
import os
import shutil
import subprocess as sp
import sys
import tempfile
import traceback
from pathlib import Path
from datetime import datetime, timezone

from discover_project import PROJECT, SERVERS, ROOT, collect, save
from preflight import identity, require, inventory, server_mapping
from review_plan import check

HOME = ROOT / '.git/openstack'
BASE = HOME/approval().get('discovery', 'unapproved')
TF = ROOT / 'terraform/envs/openstack'
SHA = approval().get('discovery_sha256')
FILES = ['main.tf', 'discovery.tf', 'ownership.tf', '.terraform.lock.hcl', 'adoption.tf.example']


def baseline():
    raw = (BASE/'report.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SHA)
    report = json.loads(raw)
    require(inventory(report, PROJECT) == json.loads((BASE/'hosts.json').read_bytes()))
    require(server_mapping(report, PROJECT) == json.loads((BASE/'mapping.json').read_bytes()))
    return report


def compare(report, expected):
    inventory(report, PROJECT)
    for field in ('hosts', 'network_id', 'router_id', 'subnet_id', 'ssd_types', 'cinder', 'quota'):
        require(report[field] == expected[field])
    require(report['cinder_zones']['az-03'] is True)
    for name, group in expected['groups'].items():
        require(report['groups'][name]['id'] == group['id'])


def attributes(conn, report):
    result = {}
    for alias, (name, uid) in SERVERS.items():
        host = report['hosts'][alias]
        response = conn.compute.get('/servers/'+uid, microversion='2.3')
        response.raise_for_status()
        vm = response.json()['server']
        require(vm['id'] == uid == host['server_id'] and vm['name'] == name and
                vm['tenant_id'] == PROJECT and vm['status'] == 'ACTIVE')
        link, = vm['os-extended-volumes:volumes_attached']
        require(link['id'] == host['boot_volume_id'] and not vm.get('image'))
        flag = link.get('delete_on_termination')
        print(alias, 'delete_on_termination', flag if type(flag) is bool else 'unknown')
        # Provider 3.6.0 reconstructs image-backed boot devices with this flag true.
        if flag is not True:
            sys.exit('BLOCKED: Nova boot policy missing or incompatible with provider importer')
        require(not vm.get('metadata') and vm.get('config_drive') in ('', 'True', 'False', True, False))
        vol = conn.block_storage.get_volume(link['id'])
        require(vol.project_id == PROJECT and vol.id == link['id'])
        result[alias] = dict(image_id=identity(vol.volume_image_metadata['image_id']),
            size=host['root_gb'], delete_on_termination=flag, key_pair=vm['key_name'] or '',
            config_drive=vm['config_drive'] in ('True', True), boot=link['id'], port=host['port_id'])
    return result


def ssh(report):
    for alias, (_, uid) in SERVERS.items():
        out = sp.check_output(['ssh','-F','/dev/null','-i',str(Path.home()/'.ssh/gitlab-key.pem'),
            '-oIdentitiesOnly=yes','-oBatchMode=yes','-oStrictHostKeyChecking=yes',
            '-oUpdateHostKeys=no','-oConnectTimeout=5','ubuntu@'+report['hosts'][alias]['floating'],
            'hostname && sudo -n cat /sys/class/dmi/id/product_uuid'],
            stderr=sp.DEVNULL, timeout=15, text=True)
        require(out.splitlines() == [alias, uid])


def prepare(work):
    for name in FILES:
        require(not (TF/name).is_symlink())
        shutil.copyfile(TF/name, work/name.removesuffix('.example'))


def tf(work, *args):
    print('Terraform', args[0], flush=True)
    proc = sp.run(['terraform', *args], cwd=work, capture_output=True, timeout=300)
    if proc.returncode:
        reason = 'replacement blocked' if b'cannot be destroyed' in proc.stderr else 'review required'
        sys.exit(f'BLOCKED: {args[0]} exit {proc.returncode}, {reason}. No apply.')


def plan_summary(work, path):
    # Only extract non-sensitive change metadata from the saved plan.
    with sp.Popen(['terraform','show','-json',str(path)], cwd=work,
                  stdout=sp.PIPE, stderr=sp.DEVNULL) as proc:
        data = sp.check_output(['jq','-ce','''{format_version,complete,errored,
            resource_drift:(.resource_drift|length), deferred_changes:(.deferred_changes|length),
            action_invocations:(.action_invocations|length),
            resource_changes:[.resource_changes[]|{address,type,mode,previous_address,
            replace_paths:.change.replace_paths,observed_id:.change.after.id,change:{actions:.change.actions,
            importing:(.change.importing!=null)}}]}'''],stdin=proc.stdout,stderr=sp.DEVNULL,timeout=90)
        require(proc.wait(timeout=10) == 0)
    return json.loads(data)


def state_check(work):
    def addresses(*args):
        return set(sp.check_output(['terraform','state','list',*args], cwd=work,
                   stderr=sp.DEVNULL, timeout=30, text=True).splitlines())

    expected = set()
    for alias, (_, uid) in SERVERS.items():
        address = f'openstack_compute_instance_v2.existing["{alias}"]'
        pair = {address, 'data.' + address}
        require(addresses('-id='+uid) == pair)
        expected.update(pair)
    require(addresses() == expected)


def report_changes(summary):
    for item in summary['resource_changes']:
        for alias in SERVERS:
            if item['address'] != f'openstack_compute_instance_v2.existing["{alias}"]':
                continue
            actions = item['change']['actions']
            fields = ['.'.join(map(str, path)) for path in item.get('replace_paths') or []]
            if actions != ['no-op']:
                print(alias, actions, 'replace_paths', fields)


def checked_plan(work):
    state_check(work)
    tf(work, 'validate', '-no-color')
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        path = Path(tmp)/'check.plan'
        try:
            tf(work,'plan','-lock-timeout=30s','-input=false','-no-color',
               '-detailed-exitcode','-out='+str(path))
        except SystemExit:
            if path.is_file():
                report_changes(plan_summary(work, path))
            raise
        summary = plan_summary(work, path)
        check('adoption', summary)
        return summary


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--import-verified', action='store_true')
    modes.add_argument('--resume-plan', action='store_true')
    args = parser.parse_args()
    expected = baseline()
    if 'OS_AUTH_URL' not in os.environ:
        sys.exit('BLOCKED: authenticated OpenRC shell required')
    require(not any(k.startswith(('TF_', 'OS_CLOUD', 'OS_DEBUG')) for k in os.environ))
    require('OS_INSECURE' not in os.environ)
    import openstack
    conn = openstack.connect(load_yaml_config=False, load_envvars=True)
    with exclusive(HOME):
        if args.import_verified or args.resume_plan:
            require_provider()
        report = collect(conn)
        compare(report, expected)
        boot = attributes(conn, report)
        ssh(report)
        require(all(not item['config_drive'] for item in boot.values()))
        if not (args.import_verified or args.resume_plan):
            print('Preflight OK. No imports.')
            return
        require(not (TF/'openstack.tfstate').exists())
        work = HOME/'adoption'
        if args.resume_plan:
            require(work.is_dir() and not work.is_symlink())
            require((work/'openstack.tfstate').is_file())
            for name in FILES:
                require((work/name.removesuffix('.example')).read_bytes() == (TF/name).read_bytes())
        else:
            work.mkdir(mode=0o700)  # Never overwrite or replay partial imports.
            prepare(work)
            save(work/'verified.auto.tfvars.json', dict(**server_mapping(report, PROJECT), observed_boot=boot))
            tf(work,'init','-input=false','-lockfile=readonly','-plugin-dir='+str(TF/'.terraform/providers'))
            tf(work,'validate','-no-color')
            for alias, (_, uid) in SERVERS.items():
                address = f'openstack_compute_instance_v2.existing["{alias}"]'
                print('Import', address)
                tf(work,'import','-input=false','-lock-timeout=30s',address,uid)
                shutil.copyfile(work/'openstack.tfstate', work/(alias+'.tfstate.backup'))
        summary = checked_plan(work)
        after = collect(conn)
        compare(after, expected)
        require(attributes(conn, after) == boot)
        ssh(after)
        save(work/('evidence-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json'),dict(observed=datetime.now(timezone.utc).isoformat(),
            discovery=SHA, project=PROJECT, active_and_ssh=list(SERVERS), plan=summary,
            boot_policy={k:v['delete_on_termination'] for k,v in boot.items()}))
        print('Plan: 0 to add, 0 to change, 0 to destroy. ACTIVE and SSH verified.')


def diagnostic(error):
    """Expose only local code locations and statically referenced names."""
    sites = []
    symbol = ''
    for frame, line in traceback.walk_tb(error.__traceback__):
        code = frame.f_code
        if code.co_filename != __file__:
            continue
        sites.append(f'{code.co_name}:{line}')
        if isinstance(error, NameError) and error.name in code.co_names:
            symbol = f' undefined={error.name}'
    return (f'BLOCKED: {type(error).__name__}{symbol}, locations {", ".join(sites)}. '
            'Preserve any partial state.')


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    os.environ['CHECKPOINT_DISABLE'] = '1'
    try:
        main()
    except Exception as error:
        sys.exit(diagnostic(error))
