"""Pull only age ciphertext over pinned SSH. Keep native GitLab archives for operator review."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess as sp
import sys

import backup_destination as dest
import recovery_bundle as bundle
from discover_project import SERVERS


def connection(host):
    address = json.loads((dest.ROOT/'docs/openstack/topology.json').read_text())['hosts'][host]['floating']
    return ['ssh', '-F', '/dev/null', '-oBatchMode=yes', '-oIdentitiesOnly=yes',
           '-oStrictHostKeyChecking=yes', '-oUpdateHostKeys=no', '-oConnectTimeout=10',
           '-i', str(Path.home()/'.ssh/gitlab-key.pem'), 'ubuntu@'+address]


def publish(kind):
    """Publish the verified backup start time, never the audit time."""
    result = dest.audit(kind)
    dest.require(result['count'] > 0)
    stamp = max((dest.CATALOG/kind).glob('*.json')).stem
    started = dest.datetime.strptime(stamp, dest.STAMP).replace(tzinfo=dest.timezone.utc)
    dest.require(started <= dest.now())
    label = 'database' if kind == 'postgresql' else 'gitlab'
    line = f'self_check_backup_last_success_seconds{{backup="{label}"}} {int(started.timestamp())}\n'
    cmd = (f'test "$(cat /sys/class/dmi/id/product_uuid)" = {SERVERS["gitlab"][1]}; '
           'cd /var/lib/prometheus/node-exporter; tmp=$(mktemp); '
           f'cat > "$tmp"; chmod 644 "$tmp"; mv -T "$tmp" backup_{label}.prom')
    sp.run(connection('gitlab')+['sudo -n bash -ec '+shlex.quote(cmd)],
           input=line.encode(), timeout=30, check=True)
    print(json.dumps(result))


def heartbeat(kind):
    config = dest.RECIPIENT.parent/'secrets.env'
    name = {'gitlab': 'HEARTBEAT_URL_GITLAB_BACKUP',
            'postgresql': 'HEARTBEAT_URL_DB_BACKUP'}[kind]
    if not config.exists():
        print('Missing '+name, file=sys.stderr)
        return
    dest.require(not config.is_symlink() and config.stat().st_uid == os.getuid()
                 and config.stat().st_mode & 0o777 == 0o600)
    urls = [line.split('=', 1)[1] for line in config.read_text().splitlines()
            if line.startswith(name+'=')]
    if not urls or urls == ['']:
        print('Missing '+name, file=sys.stderr)
        return
    dest.require(len(urls) == 1 and re.fullmatch(r'https://hc-ping\.com/[0-9a-f-]{36}', urls[0]))
    response = sp.run(['curl','-q','-fs','--max-time','15','--config','-'],
                      input=('url = "'+urls[0]+'"\n').encode(), capture_output=True, check=True)
    dest.require(response.stdout.strip() == b'OK')
    print(name+' accepted')


def pull(kind):
    dest.check_destination()
    dest.require(shutil.disk_usage(dest.DEST).free > dest.RESERVE + 5 * 1024**3)
    dest.require(not dest.RECIPIENT.is_symlink())
    recipient = dest.RECIPIENT.read_text().strip()
    dest.require(re.fullmatch('age1[a-z0-9]{58}', recipient))
    host = 'gitlab' if kind == 'gitlab' else 'k3s'
    ssh = connection(host)
    stamp = dest.now().strftime(dest.STAMP)
    stage = dest.folder(dest.DEST, kind)/('.partial-'+stamp)
    stage.mkdir(mode=0o700)
    mount = '/var/opt/gitlab' if host == 'gitlab' else '/var/lib/postgresql'
    guard = (f'test "$(hostname)" = {host}; test "$(cat /sys/class/dmi/id/product_uuid)" = {SERVERS[host][1]}; '
             f'mountpoint -q {mount}; test $(df -B1 --output=avail {mount} | tail -1) -gt 3221225472; ')

    def remote(command, output=sp.DEVNULL):
        sp.run(ssh+['sudo -n bash -e -o pipefail -c '+shlex.quote(guard+command)],
               check=True, timeout=1800, stdin=sp.DEVNULL, stdout=output, stderr=sp.DEVNULL)

    if kind == 'gitlab':
        archive = f'/var/opt/gitlab/backups/{stamp}_gitlab_backup.tar'
        remote(f'test ! -e {archive}; gitlab-backup create BACKUP={stamp} CRON=1; '
               f'tar -tf {archive} | grep -E "(^|/)backup_information.yml$" >/dev/null')
        commands = {'data.tar': f'cat {archive}', 'gitlab.rb': 'cat /etc/gitlab/gitlab.rb',
                    'gitlab-secrets.json': 'cat /etc/gitlab/gitlab-secrets.json'}
    else:
        commands = {'database.dump': 'runuser -u postgres -- pg_dump -Fc event_registration'}
    parts = {}
    for name in bundle.PARTS[kind]:
        target = stage/(name+'.age')
        with target.open('xb') as out:
            remote(commands[name]+' | age -r '+recipient, out)
        with target.open('rb') as data:
            dest.require(data.readline() == b'age-encryption.org/v1\n')
        parts[target.name] = bundle.checksum(target)
    manifest = stage/'manifest.json'
    with manifest.open('x') as out:
        json.dump(dict(kind=kind, sha256=parts), out, sort_keys=True)
    dest.publish(kind, stage, stamp, bundle.checksum(manifest))
    publish(kind)
    heartbeat(kind)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('kind', choices=['gitlab', 'postgresql'])
    parser.add_argument('--metrics-only', action='store_true')
    args = parser.parse_args()
    try:
        with (dest.HOME/'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.metrics_only:
                dest.check_destination()
                publish(args.kind)
            else:
                pull(args.kind)
    except (OSError, ValueError, sp.SubprocessError) as err:
        sys.exit('Backup stopped: '+type(err).__name__+'. Preserve partial output for review.')
