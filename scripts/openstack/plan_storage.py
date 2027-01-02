"""Produce a protected, reviewed first-allocation plan only. No apply path."""
from infrastructure_evidence import approval, exclusive, require_provider
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from datetime import datetime, timezone

from adopt_servers import HOME, TF, SHA, baseline, compare, state_check, tf, diagnostic
from discover_project import collect, PROJECT, SERVERS, save
from preflight import require, TOPOLOGY
from review_plan import check, SIZES

SOURCE = TF/'storage'
WORK = HOME/'storage'
NAMES = {'gitlab':'gitlab-data', 'k3s':'postgresql-data'}
AZ = 'az-03'
SSD = TOPOLOGY['ssd_type']
# Pin the exact reviewed resource graph, including volume_id = ...data[each.key].id.
INPUTS = {'.terraform.lock.hcl': 'bd4f41ae6abbecd10fdabb9690d1b21d170527df2eff38d51e17c5557b10f77f',
 'main.tf': 'd3ef75b8e7c740a0675e11b02fb62182bf7543f2f698369eaf2eef1226fce292',
 'targets.tf': 'b4626598dbde2ca4e6cbae24bcdfbc37064c713f2fe125a55d1eca1ce255b253'}

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_adoption():
    work = HOME/'adoption'
    require((work/'openstack.tfstate').stat().st_mode & 0o077 == 0)
    state_check(work)
    receipt = approval()
    evidence = work/receipt['adoption']
    require(not evidence.is_symlink() and digest(evidence) == receipt['adoption_sha256'])
    data = json.loads(evidence.read_bytes())
    require(data['project'] == PROJECT and data['discovery'] == SHA and set(data['active_and_ssh']) == set(SERVERS))
    check('adoption', data['plan'])


def verify_quota(cinder):
    for key, minimum in [('gigabytes',40), ('gigabytes_ssd',40), ('volumes',2),
                         ('volumes_ssd',2), ('per_volume_gigabytes',20)]:
        q = cinder[key]
        require(q['limit'] == -1 or q['limit'] - q['used'] - q['reserved'] >= minimum)
    require(cinder['gigabytes']['free'] == 40 and cinder['volumes']['used'] == 3)


def refresh(conn):
    report = collect(conn)
    compare(report, baseline())
    require(report['ssd_types'] == [SSD] and report['cinder_zones'][AZ] is True)
    verify_quota(report['cinder'])
    for name in NAMES.values():
        require(not list(conn.block_storage.volumes(name=name, details=False)))
    return report


def workspace():
    require(not WORK.is_symlink())
    WORK.mkdir(mode=0o700, exist_ok=True)
    require(WORK.stat().st_mode & 0o077 == 0)
    require(not any(p.name.endswith(('.tf','.tf.json','.tfvars','.tfvars.json','.tfstate','.tfstate.d'))
                    and p.name not in INPUTS for p in WORK.iterdir()))
    require(not any(SOURCE.glob('*.tfstate*')))
    for name, sha in INPUTS.items():
        require(digest(SOURCE/name) == sha)
        path = WORK/name
        require(not path.is_symlink())
        if not path.exists():
            with path.open('xb') as f:
                f.write((SOURCE/name).read_bytes())
        require(digest(path) == sha)
    tf(WORK, 'init','-input=false','-lockfile=readonly','-plugin-dir='+str(TF/'.terraform/providers'))
    tf(WORK, 'validate','-no-color')


def validate_changes(summary):
    for item in summary['resource_changes']:
        if item['mode'] == 'data':
            continue
        alias = item['index']
        require(alias in SIZES and not item.get('replace_paths'))
        fields = item.pop('fields')
        volume = f'openstack_blockstorage_volume_v3.data["{alias}"]'
        if item['address'] == volume:
            require(fields['name'] == NAMES[alias] and fields['availability_zone'] == AZ)
            item['reviewed_fields'] = dict(size=fields['size'], volume_type=fields['volume_type'])
        else:
            require(item['unknown_volume'] is True and fields.get('volume_id') is None)
            item['reviewed_fields'] = dict(instance_id=fields['instance_id'], volume_reference=volume)
    check('storage', summary)


def review(path):
    with sp.Popen(['terraform','show','-json',str(path)],cwd=WORK,
                  stdout=sp.PIPE,stderr=sp.DEVNULL) as proc:
        raw = sp.check_output(['jq','-ce','''{format_version,complete,errored,
          resource_drift:(.resource_drift|length),deferred_changes:(.deferred_changes|length),
          action_invocations:(.action_invocations|length),
          resource_changes:[.resource_changes[]|{address,type,index,mode,previous_address,
            replace_paths:.change.replace_paths,unknown_volume:.change.after_unknown.volume_id,
            fields:(.change.after|{name,size,volume_type,availability_zone,instance_id,volume_id}),
            change:{actions:.change.actions,importing:(.change.importing!=null)}}]}'''],
            stdin=proc.stdout,stderr=sp.DEVNULL,timeout=90)
        require(proc.wait(timeout=10) == 0)
    summary = json.loads(raw)
    validate_changes(summary)
    return summary


def main():
    require(len(sys.argv) == 1)
    verify_adoption()
    if 'OS_AUTH_URL' not in os.environ:
        sys.exit('BLOCKED: authenticated OpenRC shell required')
    require(not any(k.startswith(('TF_', 'OS_CLOUD', 'OS_DEBUG', 'OS_INSECURE')) for k in os.environ))
    import openstack
    conn = openstack.connect(load_yaml_config=False, load_envvars=True)
    report = refresh(conn)
    workspace()
    folder = Path(tempfile.mkdtemp(prefix='review-',dir=WORK))
    inputs = folder/'inputs.tfvars.json'
    save(inputs, dict(storage_review=dict(project_id=PROJECT, approved=True, existing={},
        free_gib=report['cinder']['gigabytes']['free'], cinder_zones=dict.fromkeys(SIZES, AZ))))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp)/'candidate.plan'
        result = sp.run(['terraform','plan','-input=false','-lock-timeout=30s','-detailed-exitcode',
                         '-var-file='+str(inputs),'-out='+str(path)],cwd=WORK,capture_output=True,timeout=300)
        if result.returncode != 2:
            sys.exit(f'BLOCKED: plan exit {result.returncode}, expected four creates')
        require(digest(WORK/'main.tf') == INPUTS['main.tf'])
        summary = review(path)
        refresh(conn)
        sha = digest(path)
        save(folder/'summary.json', dict(observed=datetime.now(timezone.utc).isoformat(),
             project=PROJECT, sha256=sha, plan=summary, remaining_gib=10, inputs=INPUTS))
        path.rename(folder/'storage.plan')
    print('Plan: 4 to add, 0 to change, 0 to destroy.')
    print('Review only:', folder, 'SHA256:', sha)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    os.environ['CHECKPOINT_DISABLE'] = '1'
    try:
        with exclusive(HOME):
            require_provider()
            main()
    except Exception as error:
        sys.exit(diagnostic(error).replace('Preserve any partial state.', 'No apply.'))
