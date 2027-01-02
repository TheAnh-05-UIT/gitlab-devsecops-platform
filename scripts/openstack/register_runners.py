"""Register locked, tagged project runners only. Never replace an existing runner."""
import json
import os
import runpy
import sys

from pathlib import Path
from configure_registry import ROOT, gitlab, require

BUILD = ('build-mr', 'image-mr', 'build-protected', 'image-protected')
DEPLOY = ('review', 'staging', 'production')


def register(names):
    os.umask(0o077)
    inventory = json.loads((ROOT/'ansible/inventories/openstack/hosts.json').read_text())['all']
    address = inventory['hosts']['gitlab']['ansible_host']
    require(inventory['vars']['deployment_profile'] == 'openstack' and
            address == json.loads((ROOT/'docs/openstack/topology.json').read_text())['hosts']['gitlab']['floating'],
            'Profile or endpoint mismatch')
    gitlab.CONFIG = Path.home()/'.config/gitlab-devsecops-openstack'
    require(gitlab.CONFIG.resolve() == gitlab.CONFIG and all(not (gitlab.CONFIG/f).is_symlink()
            for f in ('generated.env', 'gitlab-tokens.env', 'gitlab-tokens.tmp')), 'Unexpected config path')

    class ProjectClient(gitlab.GitLab):
        def __init__(self):
            self.address = address
            self.token = gitlab.secret('GITLAB_ADMIN_TOKEN')

        def delete(self, path):
            raise SystemExit('Refusing to replace credentials')

    api = ProjectClient()
    setup = runpy.run_path(str(ROOT/'scripts/gitlab-setup.py'))
    project = api.get('/projects/platform%2Fevent-registration')
    prefix = '/projects/' + str(project['id'])
    require(project['visibility'] == 'private' and project['ci_config_path'] == 'ci/openstack.yml'
            and not project['shared_runners_enabled'] and not project['group_runners_enabled'], 'Project scope')
    branch = api.get(prefix+'/protected_branches/main')
    require(not branch['allow_force_push'] and [a['access_level'] for a in branch['push_access_levels']] == [0]
            and [a['access_level'] for a in branch['merge_access_levels']] == [40], 'Branch policy')
    runners = api.get(prefix+'/runners', per_page=100)
    require(all(r['description'] in BUILD+DEPLOY for r in runners), 'Unreviewed runner')
    for name in names:
        key = 'RUNNER_TOKEN_' + name.upper().replace('-', '_')
        token = gitlab.secret(key, setup['TOKENS'], required=False)
        found = [r for r in runners if r['description'] == name]
        level = 'ref_protected' if name.endswith('-protected') or name in ('staging', 'production') else 'not_protected'
        if not found:
            require(not token and project['empty_repo'], 'Check prior token or existing code')
            created = api.post('/user/runners', runner_type='project_type', project_id=project['id'],
                               description=name, tag_list=name, access_level=level, locked=True,
                               run_untagged=False, maximum_timeout=3600)
            gitlab.save_secret(key, created['token'], setup['TOKENS'])
            rid = created['id']
        else:
            require(len(found) == 1 and token, 'Runner identity mismatch')
            rid = found[0]['id']
        info = api.get('/runners/'+str(rid))
        require(info['runner_type'] == 'project_type' and info['locked'] and not info['run_untagged']
                and info['tag_list'] == [name] and info['access_level'] == level
                and [p['id'] for p in info['projects']] == [project['id']], 'Runner scope mismatch')
        print(name, level, 'project locked', info['status'])
        if name in DEPLOY:
            setup['ensure_deploy_token'](api, prefix, name+'-pull', ['read_registry'], name.upper()+'_PULL_TOKEN')


if __name__ == '__main__':
    require(sys.argv[1:] in (['build'], ['deploy']), 'Specify build or deploy')
    try:
        register(BUILD if sys.argv[1] == 'build' else DEPLOY)
    except gitlab.ApiError as exc:
        sys.exit(f'GitLab HTTP {exc.status}')
    except Exception as exc:
        sys.exit(type(exc).__name__)
