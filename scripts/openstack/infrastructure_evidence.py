"""Private operator evidence for Terraform. No cloud or deployment commands."""
import fcntl
import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / '.git/openstack'


class Gate(ValueError):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def protect(path):
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise Gate('private operator workspace required')


@contextmanager
def exclusive(home=HOME):
    if not home.parent.is_dir() or home.parent.is_symlink():
        raise Gate('use a standalone checkout')
    home.mkdir(mode=0o700, exist_ok=True)
    protect(home)
    with os.fdopen(os.open(home/'lock', os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW,
                           0o600), 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def inputs():
    base = ROOT/'terraform/envs/openstack'
    return {p.name: digest(p.read_bytes()) for p in
            [base/'.terraform.lock.hcl', *sorted(base.glob('*.tf'))]}


def require_provider(home=HOME):
    path = home/'provider.json'
    protect(path)
    data = json.loads(path.read_bytes())
    if (data['valid'] is not True or data['inputs'] != inputs()
            or not data['version'].startswith('3.')
            or data['provider'] != 'registry.terraform.io/terraform-provider-openstack/openstack'):
        raise Gate('provider evidence missing or stale')


def approval(home=HOME):
    path = home/'approval.json'
    if not path.exists():
        return {}
    protect(home)
    protect(path)
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise Gate('invalid approval record')
    for key, value in data.items():
        patterns = {'discovery': r'discovery-[a-z0-9_]+', 'review': r'review-[a-z0-9_]+',
                    'adoption': r'evidence-\d{8}T\d{6}Z\.json'}
        hashes = {'discovery_sha256', 'adoption_sha256', 'plan_sha256', 'summary_sha256', 'approved_plan'}
        if (key not in patterns and key not in hashes) or not isinstance(value, str) or not re.fullmatch(
                patterns.get(key, '[a-f0-9]{64}'), value):
            raise Gate('invalid approval field')
    return data
