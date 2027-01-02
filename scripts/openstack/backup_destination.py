"""WSL controller. No remote commands, state writes or backup deletion."""
import argparse
import fcntl
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

import recovery_bundle as bundle

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT/'.git/openstack'
DEST = Path('/mnt/d/OpenStackLabBackups')
CATALOG = Path.home()/'.local/state/gitlab-devsecops-openstack/receipts'
RECIPIENT = Path.home()/'.config/gitlab-devsecops-openstack/backup-recipients.txt'
STAMP = '%Y%m%dT%H%M%SZ'
RESERVE = 5 * 1024**3
ACL = r'''
$ErrorActionPreference="Stop"
$d=Get-Item 'D:\OpenStackLabBackups'
if ($d.Attributes -band [IO.FileAttributes]::ReparsePoint) {exit 1}
$a=Get-Acl $d.FullName
$ids=@([System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value,"S-1-5-18")
$rules=$a.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier])
if (!$a.AreAccessRulesProtected -or $rules.Count -ne 2) {exit 1}
foreach ($r in $rules) {
 if ($r.IdentityReference.Value -notin $ids -or $r.AccessControlType -ne "Allow" -or
     $r.InheritanceFlags.ToString() -notmatch "ContainerInherit" -or
     $r.InheritanceFlags.ToString() -notmatch "ObjectInherit") {exit 1}
}
'''


def require(ok):
    if not ok:
        raise ValueError('unsafe or incomplete backup')


def now():
    return datetime.now(timezone.utc)


def check_destination():
    require(DEST.is_dir() and DEST.resolve() == DEST and Path('/mnt/d').is_mount())
    sp.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ACL],
           capture_output=True, check=True, timeout=30)
    require(shutil.disk_usage(DEST).free >= RESERVE)


def folder(root, kind):
    path = root/kind
    require(not path.is_symlink() and path.resolve() == path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def publish(kind, stage, stamp, trusted):
    bundle.verify(kind, stage, trusted)
    require(shutil.disk_usage(stage).free >= RESERVE)
    target = stage.parent/stamp
    receipt = folder(CATALOG,kind)/(stamp+'.json')
    require(not target.exists() and not receipt.exists())
    stage.rename(target)
    with receipt.open('x') as out:
        json.dump(dict(sha256=trusted, verified=now().isoformat()), out)
    return target


def backup_state(kind):
    require(kind in ('storage','adoption'))
    source = HOME/kind
    state = source/bundle.PARTS[kind][0]
    require(source.resolve() == source and RECIPIENT.is_file() and not RECIPIENT.is_symlink())
    bundle.regular(state)
    require(shutil.disk_usage(DEST).free > RESERVE + state.stat().st_size * 2)
    with (HOME/'lock').open('a') as lock, state.open('rb') as handle:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        before = os.fstat(handle.fileno())
        stamp = now().strftime(STAMP)
        stage = folder(DEST,kind)/('.partial-'+stamp)
        trusted = bundle.export(kind,source,stage,RECIPIENT)
        after = state.stat()
        require(os.path.samestat(before,after) and before.st_mtime_ns == after.st_mtime_ns)
        return publish(kind,stage,stamp,trusted)


def retention(stamps, current):
    # Keep the most recent verified copy per UTC day/week, always preserve latest.
    keep, days, weeks = set(), set(), set()
    for stamp in sorted(stamps,reverse=True):
        t = datetime.strptime(stamp, STAMP).replace(tzinfo=timezone.utc)
        require(t <= current)
        week = t.isocalendar()[:2]
        if (len(days)<7 and t.date() not in days) or (len(weeks)<4 and week not in weeks):
            keep.add(stamp)
        days.add(t.date())
        weeks.add(week)
    return sorted(set(stamps)-keep)


def audit(kind, root=DEST, catalog=CATALOG, current=None):
    current = current or now()
    copies = root/kind
    receipts = catalog/kind
    require(copies.resolve() == copies and receipts.resolve() == receipts)
    entries = sorted(receipts.glob('*.json'))
    stamps = [p.stem for p in entries]
    require({p.name for p in copies.glob('*')} == set(stamps))
    for p in entries:
        require(not p.is_symlink() and not (copies/p.stem).is_symlink())
        bundle.verify(kind,copies/p.stem,json.loads(p.read_text())['sha256'])
    expired = retention(stamps,current)
    age = current-datetime.strptime(stamps[-1],STAMP).replace(tzinfo=timezone.utc) if stamps else None
    return dict(kind=kind, count=len(entries), overdue=age is None or age>timedelta(hours=26),
                review_only=expired)


def drill():
    stamp = now().strftime(STAMP)
    root = folder(DEST,'synthetic')/stamp
    root.mkdir(mode=0o700)
    evidence = dict(synthetic=True, destination=str(root), free_bytes=shutil.disk_usage(DEST).free,
                    acl_verified=True, tests={})
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        src = Path(tmp)
        key = src/'identity'
        recipient = src/'recipient'
        sp.run(['age-keygen','-o',str(key)],capture_output=True,check=True)
        with recipient.open('xb') as out:
            sp.run(['age-keygen','-y',str(key)],stdout=out,stderr=sp.DEVNULL,check=True)
        for kind,names in bundle.PARTS.items():
            for name in names:
                (src/name).write_bytes(os.urandom(1024*1024))
            dest = root/kind
            trusted = bundle.export(kind,src,dest,recipient)
            restored = src/kind
            bundle.restore(kind,dest,restored,key,trusted)
            require(all(bundle.checksum(src/n)==bundle.checksum(restored/n) for n in names))
            bad = src/('damaged-'+kind)
            shutil.copytree(dest,bad)
            with (bad/(names[0]+'.age')).open('ab') as f:
                f.write(b'corruption')
            try:
                bundle.verify(kind,bad,trusted)
            except ValueError:
                pass
            else:
                raise ValueError('corruption not detected')
            evidence['tests'][kind] = dict(files=len(names), manifest_sha256=trusted,
                                         restored_equal=True, corruption_rejected=True)
    report = root/'evidence.json'
    report.write_text(json.dumps(evidence,indent=2))
    print(report, bundle.checksum(report))


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['drill','audit','state'])
    parser.add_argument('kind',nargs='?',choices=bundle.PARTS)
    args = parser.parse_args()
    try:
        check_destination()
        if args.action=='drill':
            drill()
        elif args.action=='state':
            print(backup_state(args.kind))
        else:
            results = [audit(k) for k in ([args.kind] if args.kind else bundle.PARTS)]
            print(json.dumps(results,indent=2))
            if any(r['overdue'] for r in results):
                sys.exit(2)
    except (ValueError, OSError, KeyError, sp.SubprocessError):
        sys.exit('BLOCKED: check destination, ACL, space, inputs, locks and checksums')
