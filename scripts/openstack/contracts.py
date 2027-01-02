"""Validate capacity, traffic and heartbeat policy fixtures."""
import json
import sys
from pathlib import Path

TARGETS = {
    'capacity': 'ansible/inventories/openstack/resource_budget.json',
    'traffic': 'docs/openstack/traffic-policy.json',
    'alerts': 'docs/openstack/alert-policy.json',
}


def validate(kind, value):
    if kind == 'capacity':
        bounds = {'build_concurrency':(1,1), 'build_memory_mib':(768,1280),
                  'review_max_apps':(1,1), 'review_ttl_hours':(1,24),
                  'prometheus_retention_days':(1,7), 'prometheus_limit_mib':(256,512),
                  'grafana_limit_mib':(128,384), 'postgresql_budget_mib':(384,768),
                  'system_reserved_mib':(1024,1536), 'workloads_budget_mib':(1024,1792)}
        if not isinstance(value,dict) or set(value) != set(bounds):
            raise ValueError('capacity fields')
        for key,(low,high) in bounds.items():
            if type(value[key]) is not int or not low <= value[key] <= high:
                raise ValueError('capacity bounds')
        if sum(value[k] for k in bounds if k.endswith('_mib') and k != 'build_memory_mib') > 3800:
            raise ValueError('insufficient headroom')
        return
    expected = desired(kind)
    if value != expected:
        raise ValueError('contract mismatch')


def desired(kind):
    if kind == 'capacity':
        return dict(build_concurrency=1,build_memory_mib=1024,review_max_apps=1,
                    review_ttl_hours=12,prometheus_retention_days=3,prometheus_limit_mib=384,
                    grafana_limit_mib=256,postgresql_budget_mib=512,system_reserved_mib=1024,
                    workloads_budget_mib=1280)
    if kind == 'traffic':
        expected = {'admin': {'gitlab':[22,443], 'runner':[22], 'k3s':[22,443,6443]},
                    'runner': {'gitlab':[443], 'k3s':[]}, 'k3s': {'gitlab':[443]}}
    elif kind == 'alerts':
        expected = {'gitlab':['readiness','registry'], 'runner':['offline','queue'],
                    'k3s':['node','pods','disk'], 'application':['health','errors'],
                    'postgresql':['connections','storage'], 'backup':['age','restore'],
                    'external':['heartbeat','delivery']}
    else:
        raise ValueError('unknown gate')
    return expected

if __name__ == '__main__':
    key = sys.argv[1]
    validate(key, json.loads(Path(TARGETS[key]).read_text()))
