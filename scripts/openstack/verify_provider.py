"""Validate the locked provider and record the reviewed Terraform inputs."""
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone

from infrastructure_evidence import ROOT, HOME, Gate, exclusive, inputs


def verify(home=HOME, run=subprocess.check_output):
    hashes = inputs()
    def call(*args):
        return run(['terraform', '-chdir=terraform/envs/openstack', *args],
                   stderr=subprocess.DEVNULL, timeout=60)
    call('init', '-backend=false', '-input=false', '-lockfile=readonly', '-no-color')
    info = json.loads(call('version', '-json'))
    provider = 'registry.terraform.io/terraform-provider-openstack/openstack'
    version = info['provider_selections'][provider]
    result = json.loads(call('validate', '-json'))
    if (result['valid'] is not True or result['error_count'] != 0
            or not version.startswith('3.') or hashes != inputs()):
        raise Gate('provider validation failed')
    with tempfile.NamedTemporaryFile(dir=home, mode='w', delete=False) as f:
        json.dump(dict(verified=datetime.now(timezone.utc).isoformat(),
                       terraform=info['terraform_version'], provider=provider,
                       version=version, valid=True, inputs=hashes), f)
    os.replace(f.name, home/'provider.json')


if __name__ == '__main__':
    os.chdir(ROOT)
    os.umask(0o077)
    os.environ['CHECKPOINT_DISABLE'] = '1'
    with exclusive():
        verify()
