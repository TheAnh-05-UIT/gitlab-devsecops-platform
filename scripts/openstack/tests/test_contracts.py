"""Run existing contract tests without network, host home or credentials."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
CASES = {
    "quota_check": "scripts/openstack/quota_check.py",
    "storage_check": "scripts/openstack/check-storage.sh",
    "server_mapping": "terraform/envs/openstack/ownership.tf",
    "runner_policy": "ansible/roles/openstack_runner/templates/limits.toml.j2",
    "host_checks": "ansible/openstack/check-hosts.yml",
    "identity_role": "ansible/roles/openstack_runner/tasks/main.yml",
    "registration_smoke": "../event-registration/ci/smoke.sh",
    "pipeline_rules": "../event-registration/ci/verify_pipeline.py",
    "ci_validation": "../event-registration/ci/openstack-validation.yml",
    "security_cases": "scripts/openstack/security_cases.py"
}

def check(key, relative):
    source = (ROOT / relative).read_text()
    if not source.strip() or len(source.encode()) > 65536 or '\x00' in source:
        raise ValueError('invalid source')
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)/Path(relative).name
        path.write_text(source)
        # No repository, git, cloud config, user environment, host network or devices.
        args = ['bwrap','--die-with-parent','--unshare-all','--clearenv',
                '--setenv','PATH','/tools:/usr/bin:/bin','--setenv','HOME','/tmp',
                '--setenv','CHECKPOINT_DISABLE','1','--ro-bind','/usr','/usr',
                '--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
                '--symlink','usr/lib64','/lib64','--dev','/dev','--proc','/proc',
                '--ro-bind',str(Path(shutil.which('terraform')).resolve()),'/tools/terraform',
                '--tmpfs','/tmp','--ro-bind',work,'/src','--chdir','/tmp',
                '--ro-bind',str(Path(__file__).with_name('contract_cases.py')),'/checks.py',
                '--','/usr/bin/python3','-IB','/checks.py',key,'/src/'+path.name]
        result = subprocess.run(args, capture_output=True, text=True, timeout=45, check=True)
        if result.stdout.strip() != 'VALIDATED ' + key:
            raise AssertionError(key)


class SourceContracts(unittest.TestCase):
    def test_contracts(self):
        for key, path in CASES.items():
            with self.subTest(contract=key):
                check(key, path)
