"""Operator-only age drill in tmpfs. No unpacking, execution or live restore."""
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import backup_destination as b


def inspect_archive(path):
    parts = dict(database=False, repository=False, artifacts=False, registry=False)
    version = None
    with tarfile.open(path, 'r:') as archive:
        for member in archive:
            if not member.isfile() or not member.size:
                continue
            name = member.name.removeprefix('./')
            if name == 'backup_information.yml':
                b.require(member.size < 1048576)
                info = archive.extractfile(member).read()
                match = re.search(rb"(?m)^:?gitlab_version: ['\"]?([0-9.]+(?:-ee)?)", info)
                b.require(match is not None)
                version = match[1].decode()
            parts['database'] |= name.startswith('db/') and '.sql' in name
            parts['repository'] |= name.startswith('repositories/') and name.endswith('.bundle')
            for key in ('artifacts', 'registry'):
                if name in (key+'.tar.gz', key+'.tar'):
                    with tarfile.open(fileobj=archive.extractfile(member), mode='r|*') as nested:
                        parts[key] = any(item.isfile() and item.size for item in nested)
    b.require(version == '19.6.4')
    return dict(version=version, nonempty_entries=parts)


def main():
    os.umask(0o077)
    b.require(sys.stdin.isatty())
    b.check_destination()
    b.require(b.audit('gitlab')['count'])
    receipt = max((b.CATALOG/'gitlab').glob('*.json'))
    source = b.DEST/'gitlab'/receipt.stem
    key = Path.home()/'.local/share/gitlab-devsecops-openstack/openstack-lab.age'
    b.require(subprocess.check_output(['findmnt','-no','FSTYPE','/dev/shm']).strip() == b'tmpfs')
    b.require(shutil.disk_usage('/dev/shm').free > 2*sum(p.stat().st_size for p in source.iterdir()))
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir='/dev/shm') as folder:
        root = Path(folder)
        for part in b.bundle.PARTS['gitlab']:
            with (root/part).open('xb') as out:
                subprocess.run(['age','-d','-i',key,source/(part+'.age')],stdout=out,check=True)
            b.bundle.regular(root/part)
        result = inspect_archive(root/'data.tar')
        b.require(isinstance(json.loads((root/'gitlab-secrets.json').read_bytes()).get('gitlab_rails'),dict))
        b.require(b'external_url' in (root/'gitlab.rb').read_bytes())
    result.update(backup=receipt.stem, seconds=round(time.monotonic()-start),
                  manifest=json.loads(receipt.read_text())['sha256'], full_restore=False)
    with (b.HOME/f'archive-check-{time.time_ns()}.json').open('x') as out:
        json.dump(result,out)
    print(json.dumps(result))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        sys.exit('Archive check stopped: '+type(error).__name__)
