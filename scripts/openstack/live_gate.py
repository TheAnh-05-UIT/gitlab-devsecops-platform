"""Build an approval request. The offline CLI has no way to grant live authority."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
READS = {
    'discovery': [('server','list','--long'),('quota','show')],
    'network': [('security','group','list'),('port','list')],
    'storage': [('volume','list')],
}


def request(task):
    if task not in READS:
        raise ValueError('no reviewed live adapter')
    return {'task':task, 'status':'AWAITING_APPROVAL',
            'commands':[list(('openstack',*args,'-f','json')) for args in READS[task]],
            'quota_change':0,'required':['operator approval','verified project UUID','project-scoped cloud']}


def execute(task, authorized_reader=None):
    proposal = request(task)
    if authorized_reader is None:
        raise PermissionError('live reader disabled')
    # Injected transport must filter by ownership and redact output. No arbitrary argv from queue.
    return [authorized_reader(tuple(argv)) for argv in proposal['commands']]


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('task',choices=READS)
    print(json.dumps(request(parser.parse_args().task),indent=2))
