"""Configure the private OpenStack application registry without AWS demo resources."""
import base64
import json
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import gitlab
from registry import Registry


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def configure():
    os.umask(0o077)
    inventory = json.loads((ROOT / 'ansible/inventories/openstack/hosts.json').read_text())['all']
    require(inventory['vars']['deployment_profile'] == 'openstack', 'Wrong profile')
    address = inventory['hosts']['gitlab']['ansible_host']
    topology = json.loads((ROOT / 'docs/openstack/topology.json').read_text())
    require(address == topology['hosts']['gitlab']['floating'], 'GitLab IP drift')
    gitlab.CONFIG = Path.home() / '.config/gitlab-devsecops-openstack'
    require(gitlab.CONFIG.resolve() == gitlab.CONFIG, 'Unexpected config path')
    for filename in ('generated.env', 'gitlab-tokens.env', 'gitlab-tokens.tmp'):
        require(not (gitlab.CONFIG / filename).is_symlink(), 'Unsafe credential path')
    # Explicit endpoint for the shared client. Do not load the legacy inventory.
    class Client(gitlab.GitLab):
        def __init__(self):
            self.address = address
            self.token = gitlab.secret('GITLAB_ADMIN_TOKEN')

        def delete(self, path):
            raise SystemExit('Existing settings require manual review')

    api = Client()
    setup = runpy.run_path(str(ROOT / 'scripts/gitlab-setup.py'))
    require(api.get('/user')['is_admin'], 'Not the expected admin')
    setup['ensure_settings'](api.get('/application/settings'), setup['INSTANCE'],
                             lambda **data: api.put('/application/settings', **data), 'instance')
    require(api.get('/application/settings')['signup_enabled'] is False, 'Sign-up remains enabled')
    group = setup['ensure_group'](api, setup['GROUP'])
    require(group['visibility'] == 'private', 'Group visibility')
    name = 'event-registration'
    path = f"{group['full_path']}/{name}"
    project = api.find('/projects/' + gitlab.quote(path))
    if project is None:
        project = api.post('/projects', name=name, path=name, namespace_id=group['id'],
                           initialize_with_readme=False, shared_runners_enabled=False,
                           ci_config_path='ci/openstack.yml', **setup['PROJECT'], **setup['PROJECTS'][name])
    require(project['visibility'] == 'private' and project['path_with_namespace'] == path,
            'Wrong project or visibility')
    prefix = f"/projects/{project['id']}"
    details = api.get(prefix)
    require(not details['shared_runners_enabled'] and details['container_registry_enabled'],
            'Check shared runners and project Registry')
    print('Registry cleanup enabled:', (details.get('container_expiration_policy') or {}).get('enabled'))
    patterns = setup['PROTECTED_IMAGES'][name]
    setup['ensure_protected_images'](api, project, patterns)
    rules = api.get(prefix + '/registry/protection/repository/rules')
    for image in patterns:
        require(any(r['repository_path_pattern'] == image and
                    r['minimum_access_level_for_push'] == 'maintainer' and
                    r['minimum_access_level_for_delete'] == 'maintainer' for r in rules),
                'Missing release protection')
    key = 'REGISTRY_PULL_TOKEN'
    setup['ensure_deploy_token'](api, prefix, 'k3s-pull', ['read_registry'], key)
    active = [r for r in api.get(prefix + '/deploy_tokens', per_page=100)
              if r['name'] == 'k3s-pull' and not r['revoked'] and not r['expired']]
    require(len(active) == 1 and active[0]['scopes'] == ['read_registry'], 'Incorrect pull scope')
    class PullClient(Registry):
        def __init__(self):
            self.address = address
            self.credentials = tuple(gitlab.secret(k, setup['TOKENS']) for k in (key+'_USER', key))

    pull = PullClient()
    for image in patterns:
        token = pull.bearer(image, 'pull,push')
        require(token, 'Missing Registry authorization')
        # Inspect granted actions, then have the registry validate this same token.
        claims = json.loads(base64.urlsafe_b64decode(token.split('.')[1] + '==='))
        grants = [g for g in claims['access'] if g['name'] == image]
        require(len(grants) == 1 and grants[0]['actions'] == ['pull'], 'Unexpected Registry grant')
        headers = {'Authorization': 'Bearer ' + token}
        host = 'registry.' + gitlab.DOMAIN
        code, _, _ = gitlab.request(host, address, 'GET', '/v2/', headers)
        require(code == 200, 'Registry rejected token')
        status, _, body = gitlab.request(host, address, 'GET', f'/v2/{image}/tags/list', headers)
        require(status == 200 or (status == 404 and json.loads(body)['errors'][0]['code'] == 'NAME_UNKNOWN'),
                'Registry read access failed')
        print(image, 'protected; read_registry only; tags HTTP', status)


if __name__ == '__main__':
    try:
        configure()
    except gitlab.ApiError as exc:
        sys.exit(f'GitLab HTTP {exc.status}. Review settings before retry.')
    except Exception as exc:
        sys.exit('Stopped: ' + type(exc).__name__)
