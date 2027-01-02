"""Provider-neutral export and isolated restore of prepared artifacts, never a live DB."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

PARTS = {'gitlab': ('data.tar','gitlab.rb','gitlab-secrets.json'),
         'postgresql': ('database.dump',),
         'adoption': ('openstack.tfstate',), 'storage': ('storage.tfstate',)}


def checksum(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def regular(path):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError('missing artifact')


def transform(command, source, dest):
    with dest.open('xb') as output:
        sp.run([*command,str(source)],stdout=output,stderr=sp.DEVNULL,check=True)
    regular(dest)


def export(kind, source, dest, recipients):
    # A fresh directory, no reuse of partial exports. Publish manifest last.
    dest.mkdir(mode=0o700)
    parts = {}
    for name in PARTS[kind]:
        regular(source/name)
        target = dest/(name+'.age')
        transform(['age','-R',str(recipients)],source/name,target)
        parts[target.name] = checksum(target)
    manifest = dest/'manifest.json'
    with manifest.open('x') as handle:
        json.dump(dict(kind=kind,sha256=parts),handle,sort_keys=True)
    return checksum(manifest)


def verify(kind, source, trusted_hash):
    manifest = source/'manifest.json'
    regular(manifest)
    if checksum(manifest) != trusted_hash:
        raise ValueError('untrusted manifest')
    expected = json.loads(manifest.read_text())
    actual = {}
    for name in PARTS[kind]:
        part = source/(name+'.age')
        regular(part)
        actual[part.name] = checksum(part)
    if expected != dict(kind=kind,sha256=actual):
        raise ValueError('integrity failure')


def restore(kind, source, dest, identity_file, trusted_hash):
    verify(kind,source,trusted_hash)
    dest.mkdir(mode=0o700)
    for name in PARTS[kind]:
        transform(['age','--decrypt','-i',str(identity_file)],source/(name+'.age'),dest/name)
    (dest/'DECRYPTED').touch(exist_ok=False)


if __name__=='__main__':
    import os
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['export','verify','restore'])
    parser.add_argument('kind',choices=PARTS)
    parser.add_argument('source',type=Path)
    parser.add_argument('--dest',type=Path)
    parser.add_argument('--key-file',type=Path)
    parser.add_argument('--trusted-hash')
    a=parser.parse_args()
    try:
        if a.action=='verify':
            verify(a.kind,a.source,a.trusted_hash)
        elif not a.dest or not a.key_file:
            parser.error('destination and key file required')
        elif a.action=='export':
            print(export(a.kind,a.source,a.dest,a.key_file))
        else:
            restore(a.kind,a.source,a.dest,a.key_file,a.trusted_hash)
    except (OSError,ValueError,sp.CalledProcessError):
        sys.exit('Incomplete or invalid bundle. Do not use partial output.')
