"""Single approved storage plan. Verification mode cannot invoke apply."""
import argparse
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from datetime import datetime, timezone

from adopt_servers import ssh
from infrastructure_evidence import exclusive, approval, require_provider
from discover_project import ROOT, PROJECT, SERVERS, collect, save
from plan_storage import (WORK, HOME, SOURCE, NAMES, AZ, SSD, SIZES, INPUTS, baseline,
                          digest, refresh, review, verify_adoption)
from preflight import require, identity

APPROVAL = approval()
REVIEW = WORK/APPROVAL.get('review', 'unapproved')
PLAN = REVIEW/'storage.plan'
SHA = APPROVAL.get('plan_sha256')
SUMMARY = APPROVAL.get('summary_sha256')
STATE = WORK/'storage.tfstate'
ATTEMPT = REVIEW/'execution'


def protected(path):
    require(not path.is_symlink() and path.stat().st_uid == os.getuid()
            and path.stat().st_mode & 0o077 == 0)


def local_checks():
    for path in (HOME, WORK, REVIEW, PLAN, REVIEW/'summary.json'):
        protected(path)
    require(digest(PLAN) == SHA and digest(REVIEW/'summary.json') == SUMMARY)
    summary = json.loads((REVIEW/'summary.json').read_bytes())
    require(summary['project'] == PROJECT and summary['sha256'] == SHA and summary['inputs'] == INPUTS)
    for name, sha in INPUTS.items():
        require(digest(WORK/name) == digest(SOURCE/name) == sha)
    require(not any(p.name.endswith(('.tf','.tf.json','.tfvars','.tfvars.json','.tfstate.d'))
                    and p.name not in INPUTS for p in WORK.iterdir()))
    require(not (WORK/'.terraform/environment').exists())
    provider = WORK/'.terraform/providers/registry.terraform.io/terraform-provider-openstack/openstack/3.6.0/linux_amd64/terraform-provider-openstack_v3.6.0'
    require(digest(provider) == '8f087772d39b0143027b85db054c5484dd1597d751d04bf9d633bb6d6c2031ad')
    verify_adoption()
    require(review(PLAN) == summary['plan'])
    return summary


def snapshot(source, target):
    protected(source)
    require(source.is_file() and not target.exists())
    with source.open('rb') as src, target.open('xb') as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    protected(target)


def first_apply(conn):
    require(not ATTEMPT.exists() and not any(WORK.glob('*.tfstate*')))
    ssh(baseline())
    before = refresh(conn)
    local_checks()
    require(not any(WORK.glob('*.tfstate*')))
    ATTEMPT.mkdir(mode=0o700)
    snapshot(HOME/'adoption/openstack.tfstate', ATTEMPT/'adoption.tfstate.backup')
    save(ATTEMPT/'before.json', dict(storage_state='absent', quota=before['cinder']['gigabytes'],
                                    project=PROJECT, plan=SHA, observed=before['observed']))
    require(digest(PLAN) == SHA)
    print('Applying only the approved storage.plan', flush=True)
    try:
        result = sp.run(['terraform','apply','-input=false','-lock-timeout=30s',
                         '-parallelism=1',str(PLAN)], cwd=WORK, capture_output=True)
    finally:
        if STATE.exists():
            snapshot(STATE, ATTEMPT/'storage.tfstate.backup')
    if result.returncode:
        sys.exit(f'BLOCKED: apply exit {result.returncode}. Preserve partial state. Do not retry apply.')


def volumes(report, ids):
    original = baseline()
    require(report['project_id'] == PROJECT and set(ids) == set(SIZES))
    require(set(report['hosts']) == set(SERVERS) and len(set(ids.values())) == 2)
    require(report['ssd_types'] == [SSD] and report['cinder_zones'][AZ] is True)
    for key in ('network_id','subnet_id','router_id'):
        require(report[key] == original[key])
    for alias, host in report['hosts'].items():
        old = original['hosts'][alias]
        for key in old.keys() - {'data_volumes','volumes','security_groups'}:
            require(host[key] == old[key])
        require(set(host['security_groups']) == set(old['security_groups']))
        require([v for v in host['volumes'] if v['device'] == '/dev/vda'] == old['volumes'])
        if alias == 'runner':
            require(not host['data_volumes'] and len(host['volumes']) == 1)
            continue
        uid = identity(ids[alias])
        require(host['data_volumes'] == [uid] and len(host['volumes']) == 2)
        data, = [v for v in host['volumes'] if v['id'] == uid]
        require(data['bootable'] is False and data['volume_type'] == 'ssd'
                and data['size'] == SIZES[alias] and data['cinder_zone'] == AZ
                and data['device'] and data['device'] != '/dev/vda')
    quota = report['cinder']
    require(quota['gigabytes'] == dict(limit=150, used=140, reserved=0, free=10))
    for key, count in [('volumes',5),('volumes_ssd',5),('gigabytes_ssd',140)]:
        require(quota[key]['used'] == count and quota[key]['reserved'] == 0)


def verify(conn):
    protected(ATTEMPT)
    protected(STATE)
    folder = Path(tempfile.mkdtemp(prefix='verification-', dir=ATTEMPT))
    snapshot(STATE, folder/'storage.tfstate.backup')
    ids = json.loads(sp.check_output(['terraform','output','-json','attached_data_volumes'],
                                    cwd=WORK, stderr=sp.DEVNULL, timeout=60))
    report = collect(conn)
    volumes(report, ids)
    for alias, uid in ids.items():
        require(conn.block_storage.get_volume(uid).name == NAMES[alias])
    ssh(report)
    inputs = folder/'maintenance.tfvars.json'
    save(inputs, dict(storage_review=dict(project_id=PROJECT, approved=True, existing=ids,
        free_gib=report['cinder']['gigabytes']['free'], cinder_zones=dict.fromkeys(SIZES, AZ))))
    result = sp.run(['terraform','plan','-input=false','-lock-timeout=30s','-detailed-exitcode',
                     '-var-file='+str(inputs)],cwd=WORK,capture_output=True,timeout=300)
    if result.returncode:
        sys.exit(f'BLOCKED: maintenance plan exit {result.returncode}. No further apply.')
    evidence = folder/'evidence.json'
    save(evidence, dict(observed=datetime.now(timezone.utc).isoformat(), project=PROJECT,
        approved_plan=SHA, active_and_ssh=list(SERVERS), volume_ids=ids,
        attachments={a:dict(server=h['server_id'], volumes=h['volumes']) for a,h in report['hosts'].items()},
        quota=report['cinder']['gigabytes'], maintenance_plan_exit=0))
    print('Verified ACTIVE, SSH, attachments, 10 GiB free and no-op:', evidence)
    print("Evidence SHA-256:", digest(evidence))


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--apply-approved', action='store_true')
    mode.add_argument('--verify-only', action='store_true')
    mode.add_argument('--check-local', action='store_true')
    args = parser.parse_args()
    require(not any(k.startswith(('TF_', 'OS_CLOUD', 'OS_DEBUG', 'OS_INSECURE')) for k in os.environ))
    os.chdir(ROOT)
    with exclusive():
        require_provider()
        require(APPROVAL == approval() and SHA and SUMMARY)
        local_checks()
        if args.check_local:
            print('Local scope and checksums verified. No cloud calls.')
            return
        if 'OS_AUTH_URL' not in os.environ:
            sys.exit('BLOCKED: authenticated OpenRC shell required')
        import openstack
        conn = openstack.connect(load_yaml_config=False, load_envvars=True)
        if args.apply_approved:
            require(APPROVAL == approval() and APPROVAL.get('approved_plan') == SHA)
            require_provider()
            first_apply(conn)
        verify(conn)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    os.environ['CHECKPOINT_DISABLE'] = '1'
    try:
        main()
    except Exception as error:
        import traceback
        sites = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__]
        sys.exit(f'BLOCKED: {type(error).__name__} at {sites}. Preserve workspace and verify before retry.')
