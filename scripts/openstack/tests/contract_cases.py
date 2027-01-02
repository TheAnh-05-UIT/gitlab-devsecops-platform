"""Offline behavior checks executed by test_contracts in Bubblewrap."""
import itertools
import json
from pathlib import Path
import resource
import subprocess as sp
import sys
import tomllib

resource.setrlimit(resource.RLIMIT_FSIZE,(2**20,2**20))
resource.setrlimit(resource.RLIMIT_CPU,(12,12))
resource.setrlimit(resource.RLIMIT_NOFILE,(96,96))
key, name = sys.argv[1:]
source = Path(name).read_text()


def run(argv, data='', code=0, env=None, case='candidate'):
    try:
        response = sp.run(argv, input=data, capture_output=True, text=True, timeout=6, env=env,
                          errors='replace')
    except sp.TimeoutExpired:
        sys.exit(f'CASE {case} expected={code} actual=timeout error=timeout')
    # Never forward the candidate's messages, paths, data or traceback text.
    if response.returncode != code or 'Traceback' in response.stderr:
        error = next((kind for kind in ('SyntaxError','KeyError','TypeError','ValueError',
                      'AttributeError','ImportError','Traceback') if kind in response.stderr),
                     'unexpected_exit')
        sys.exit(f'CASE {case} expected={code} actual={response.returncode} error={error}')
    return response.stdout.strip()


def program(value, code=0, case='candidate'):
    return run(['python3','-IB',name],json.dumps(value),code,case=case)


if key == 'quota_check':
    base = {'vcpu':8,'ram_gb':12,'volume_gb':150}
    for used in (0,3,8):
        report = {k:dict(limit=v,used=used) for k,v in base.items()}
        assert json.loads(program(report)) == {k:v-used for k,v in base.items()}
    for value in [None,{},dict(report,unknown={}),*[dict(report,vcpu=dict(limit=8,used=x))
                  for x in (-1,9,True,'0',None,1.5)]]:
        assert not program(value,2)
    assert not run(['python3','-IB',name],'{',2)
elif key == 'storage_check':
    run(['shellcheck',name])
    for argv,code in [('1 1',0),('0 1',1),('5 7',1),('1000 9',0),('0 0',2),
                      ('-1 4',2),('01 2',2),('1000000 3',2),('a 1',2),('',2),('1 2 3',2)]:
        run(['bash',name,*argv.split()],code=code)
elif key == 'server_mapping':
    import re
    assert not re.search(r'\b(resource|data|module|provider|terraform|file|external|backend|import)\b',source)
    run(['terraform','fmt','-check',name])
    Path('ownership.tf').write_text(source)
    Path('inputs.tf').write_text('variable "approved_servers" { type = map(string) }')
    for hosts in [('gitlab','runner','k3s'),('k3s',),('test-host',)]:
        value = dict.fromkeys(hosts,'fixture')
        out = run(['terraform','console','-var','approved_servers='+json.dumps(value)],
                  'jsonencode(local.adoption_addresses)\n')
        assert json.loads(json.loads(out)) == {
            host:'openstack_compute_instance_v2.existing['+json.dumps(host)+']' for host in hosts}
elif key=='ci_validation':
    import yaml
    assert yaml.safe_load(source) == {'release-policy':dict(stage='test',
        image='python:3.14.11-slim-bookworm',tags=['$RUNNER'],
        script=['python -B ci/verify_pipeline.py < ci/promotion.json']),
        'verify-review-rollback':dict(stage='review', image='alpine/k8s:1.37.4',
            tags=['review'], resource_group='review', needs=['publish','review'],
            rules=[{'if':'$CI_PIPELINE_SOURCE == "merge_request_event"',
                    'changes':['ci/rollout.sh','ci/test-review-rollback.sh']}],
            script=['bash ci/test-review-rollback.sh'])}
elif key in ('host_checks','identity_role','runner_policy'):
    from jinja2.sandbox import SandboxedEnvironment
    from jinja2 import StrictUndefined
    import yaml
    env = SandboxedEnvironment(undefined=StrictUndefined)
    if key=='runner_policy':
        for n in [768,1001,1280]:
            assert tomllib.loads(env.from_string(source).render(build_memory_mib=n)) == {
                'runners':{'docker':dict(memory=f'{n}m',privileged=False,disable_cache=True,
                                        pull_policy=['always'],volumes=[])}}
    else:
        tasks = yaml.safe_load(source)
        if key=='host_checks':
            play, = tasks
            assert set(play) <= {'name','hosts','gather_facts','become','tasks'}
            assert play['hosts']=='all' and play['gather_facts'] is True and play['become'] is False
            tasks = play['tasks']
        task, = tasks
        assert set(task) <= {'name','ansible.builtin.assert'}
        checks = task['ansible.builtin.assert']['that']
        assert isinstance(checks,list) and checks
        expressions = [env.compile_expression(x) for x in checks]
        if key=='host_checks':
            for host,ram,profile,match in itertools.product(['gitlab','runner','k3s','other'],
                    [1749,1750,3499,3500],['openstack','lab'],[False,True]):
                facts = dict(hostname=host if match else 'wrong',memtotal_mb=ram)
                got = all(x(inventory_hostname=host,ansible_facts=facts,deployment_profile=profile)
                          for x in expressions)
                assert got == (match and profile=='openstack' and host!='other'
                               and ram >= (1750 if host=='runner' else 3500))
        else:
            for host,concurrency,ram in itertools.product(['runner','gitlab'],[0,1,2],[767,768,1280,1281]):
                assert all(x(inventory_hostname=host,build_concurrency=concurrency,build_memory_mib=ram)
                           for x in expressions) == (host=='runner' and concurrency==1 and 768<=ram<=1280)
elif key=='security_cases':
    rows = [dict(runner=r,namespace=n,allowed=r==n) for r,n in
            itertools.product(['build','review','staging','production'],['review','staging','production'])]
    program(rows)
    for i in range(len(rows)):
        changed = rows.copy()
        changed[i] = dict(rows[i],allowed=not rows[i]['allowed'])
        program(changed,1)
    for bad in [None,[],rows[:-1],rows+rows[:1],rows[1:]+rows[1:2],[{}]]:
        program(bad,1)
elif key=='pipeline_rules':
    prod = dict(when='manual',needs=['publish','staging'])
    good = dict(production=prod, staging=dict(needs=['publish']))
    program(good,case='valid_default_allow_failure')
    program(dict(good,staging=dict(needs=['publish'],allow_failure=False)),
            case='valid_explicit_false')
    program(dict(production=dict(when='manual',needs=['staging','publish','extra']),
                 staging=dict(needs=['publish','extra'])),case='valid_additional_needs')
    invalid = {
        'null_input': None,
        'missing_jobs': {},
        'automatic_production': dict(good,production=dict(prod,when='always')),
        'missing_staging_dependency': dict(good,production=dict(prod,needs=['publish'])),
        'staging_cycle': dict(good,staging=dict(needs=['publish','production'])),
        'staging_allow_failure': dict(good,staging=dict(needs=['publish'],allow_failure=True)),
        'staging_string_needs': dict(good,staging=dict(needs='publish')),
        'production_string_needs': dict(good,production=dict(prod,needs='publish staging')),
        'production_missing_publish': dict(good,production=dict(prod,needs=['staging'])),
        'staging_missing_publish': dict(good,staging=dict(needs=[])),
        'missing_when': dict(good,production=dict(needs=prod['needs'])),
        'missing_needs': dict(good,staging={}),
        'nonstring_production_need': dict(good,production=dict(prod,needs=prod['needs']+[1])),
        'nonstring_staging_need': dict(good,staging=dict(needs=['publish',None])),
        'invalid_allow_failure_type': dict(good,staging=dict(needs=['publish'],allow_failure='false')),
    }
    for case,bad in invalid.items():
        program(bad,1,case)
    run(['python3','-IB',name],'{',1,case='malformed_json')
elif key=='registration_smoke':
    run(['shellcheck',name])
    Path('curl').write_text("""#!/bin/bash
echo called >>/tmp/calls
case "${!#}" in
*/api/version) echo '{"version":"abc"}';;
*/api/events) echo '[1]';;
*/registrations) if test -f /tmp/first; then echo 409; else touch /tmp/first; echo 201; fi;;
*/) echo '<h1>Đăng ký sự kiện</h1>';;
esac
""")
    Path('curl').chmod(0o700)
    for args,code in [(['bad'],2),(['--write','extra'],2),([],0),(['--write'],0)]:
        run(['bash',name,'test.invalid','abc',*args],code=code,env={'PATH':'/tmp:/usr/bin'})
        if code:
            assert not Path('calls').exists()
    assert Path('first').exists() and len(Path('calls').read_text().splitlines())==8
    run(['bash',name,'test.invalid','wrong'],code=1,env={'PATH':'/tmp:/usr/bin'})
else:
    raise ValueError('unknown gate')
print('VALIDATED',key)
