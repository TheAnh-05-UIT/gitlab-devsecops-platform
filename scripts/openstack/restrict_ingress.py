"""Remove only the two reviewed IPv4 ingress exceptions. No SSH rule changes."""
import logging
import os
import subprocess as sp
import sys
import tempfile
from pathlib import Path

from adopt_servers import HOME, PROJECT, baseline, require, save, ssh

PORTS = {'sg-default': 53, 'sg-k3s': 6443}


def match(rule, port):
    return (rule.get('direction') == 'ingress' and rule.get('ethertype') == 'IPv4'
            and rule.get('protocol') == 'tcp' and rule.get('port_range_min') == port
            and rule.get('port_range_max') == port and rule.get('remote_ip_prefix') == '0.0.0.0/0'
            and not rule.get('remote_group_id') and not rule.get('remote_address_group_id'))


def inspect(net, report):
    for host in report['hosts'].values():
        p = net.get_port(host['port_id'])
        require(p.project_id == PROJECT and p.device_id == host['server_id'] and p.is_port_security_enabled)
        require(sorted(p.security_group_ids) == sorted(host['security_groups']))
    pending = {}
    for name, group in report['groups'].items():
        current = net.get_security_group(group['id'])
        require(current.project_id == PROJECT and current.name == name)
        fields = group['rules'][0].keys()
        remaining = list(group['rules'])
        for rule in current.security_group_rules:
            remaining.remove({k: rule.get(k) for k in fields})
            if name in PORTS and match(rule, PORTS[name]):
                require(name not in pending and rule['security_group_id'] == group['id'])
                pending[name] = rule['id']
        require(not remaining or (name in PORTS and len(remaining) == 1 and match(remaining[0], PORTS[name])))
        if name in PORTS:
            expected = {h['port_id'] for h in report['hosts'].values() if group['id'] in h['security_groups']}
            require({p.id for p in net.ports(project_id=PROJECT) if group["id"] in p.security_group_ids} == expected)
    return pending


def main():
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    require('OS_AUTH_URL' in os.environ)
    import openstack
    conn = openstack.connect(load_yaml_config=False, load_envvars=True)
    require(conn.current_project_id == PROJECT)
    report = baseline()
    net = conn.network
    pending = inspect(net, report)
    ssh(report)
    for host in report['hosts'].values():
        result = sp.check_output(['ssh', '-F', '/dev/null', '-i', str(Path.home()/'.ssh/gitlab-key.pem'),
            '-oIdentitiesOnly=yes', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes', '-oUpdateHostKeys=no',
            'ubuntu@'+host['floating'], "ss -Hlnut '( sport = :53 or sport = :6443 )'"], text=True, timeout=15)
        require(all(row.split()[4].startswith('127.') and row.split()[4].endswith(':53')
                    for row in result.splitlines()))
    folder = Path(tempfile.mkdtemp(prefix='ingress-', dir=HOME))
    save(folder/'before.json', dict(groups=report['groups'], pending=pending))
    print(folder, 'pending:', {n: PORTS[n] for n in pending})
    if pending:
        require(sys.stdin.isatty() and input('Keep SSH open. Horizon console verified? Type REMOVE 53 6443: ') == 'REMOVE 53 6443')
    for name in PORTS:
        if name not in pending:
            continue
        require(inspect(net, report) == pending)
        net.delete_security_group_rule(pending.pop(name), ignore_missing=False)
        ssh(report)
        require(inspect(net, report) == pending)
        print(name, 'verified, fresh SSH OK')
    save(folder/'verified.json', dict(project=PROJECT, removed_or_absent=PORTS, ssh=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        sys.exit('STOP: ' + type(exc).__name__ + '. Check OpenRC, group drift, ports and SSH before retry.')
