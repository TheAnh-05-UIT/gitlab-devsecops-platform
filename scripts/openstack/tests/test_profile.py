import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from jinja2 import Environment
import yaml

from contracts import TARGETS, desired, validate
import live_gate
import recovery_bundle as backup

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT.parent/'event-registration'


class Profile(unittest.TestCase):
    def test_frozen_inputs(self):
        for key,path in TARGETS.items():
            data=json.loads((ROOT/path).read_text())
            self.assertEqual(data,desired(key))
            validate(key,data)

    def test_no_cloud(self):
        for key in live_gate.READS:
            with self.assertRaises(PermissionError):
                live_gate.execute(key)
            calls=[]
            live_gate.execute(key,calls.append)
            self.assertTrue(all(x[2] in ('show','list','group') for x in calls))
        with self.assertRaises(ValueError):
            live_gate.request('adoption')

    def test_roles(self):
        # Baselines from before any migration changes. All lookup calls use dummy values.
        env=Environment(trim_blocks=True)
        env.globals.update(lookup=lambda *a,**kw:'dummy')
        env.filters.update(to_json=json.dumps,b64encode=lambda x:base64.b64encode(x.encode()).decode(),
                           hash=lambda x,algo:hashlib.sha256(x.encode()).hexdigest())
        context=dict(internal_dns_records={'*.apps':'192.0.2.3'},build_runner_runners=[
            dict(name='build-mr',image=False),dict(name='image-mr',image=True)],
            k3s_environments={'review':'review-runner','production':'deploy-runner','staging':'deploy-runner'},
            k3s_address='192.0.2.3',kubernetes_runner_config_dir='/mock',monitoring_config_dir='/mock',
            build_runner_config_dir='/mock',monitoring_app_namespaces=['staging','production'],
            kubernetes_runner_name='review',internal_dns_address='192.0.2.3')
        for path in ['gitlab/templates/gitlab.rb.j2','k3s/templates/config.yaml.j2',
                     'build_runner/templates/config.toml.j2','k3s/templates/platform.yaml.j2',
                     'monitoring/templates/monitoring.yaml.j2','kubernetes_runner/templates/runner.yaml.j2']:
            relative='ansible/roles/'+path
            expected = {
                "gitlab/templates/gitlab.rb.j2": "634b8c8f5217dd06e8b3f8a0b0f63f46fb5b8d3e187e6e97dc83214da36cfe9d",
                "k3s/templates/config.yaml.j2": "5027bcbdd8129eb3302387e2287a0392d050f9f2635bc628b0c39d4da3d27386",
                "build_runner/templates/config.toml.j2": "7ebe485b2c9f23eedf8965b7079e446454d147aecccaf09996a795f8f922a69a",
                "k3s/templates/platform.yaml.j2": "9b4a618af2e84d79eede52b2bb5f558061620412af0022f728ceb17b745382d7",
                "monitoring/templates/monitoring.yaml.j2": "740e3fa5a1b2196db81c90c9649ffdc8a509f1978c97105b50788c03edaec320",
                "kubernetes_runner/templates/runner.yaml.j2": "df819aa323b4ce99590c3d194cf25f3cf86508d19651083e39c083f8f24dacac"
            }[path]
            rendered=env.from_string((ROOT/relative).read_text()).render(**context)
            self.assertEqual(hashlib.sha256(rendered.encode()).hexdigest(), expected, path)
        profile=yaml.safe_load((ROOT/'ansible/openstack/profile.yml').read_text())
        context.update(k3s_environments=profile['k3s_environments'],k3s_review_volumes=1,
                       k3s_review_memory=profile['k3s_review_memory'])
        template=(ROOT/'ansible/roles/k3s/templates/platform.yaml.j2').read_text()
        docs=list(yaml.safe_load_all(env.from_string(template).render(**context)))
        actual={o['metadata']['namespace']:o['subjects'][0]['namespace'] for o in docs
                if o and o['kind']=='RoleBinding'}
        self.assertEqual(actual,{'review':'review-runner','staging':'staging-runner','production':'production-runner'})
        self.assertEqual(next(o for o in docs if o and o['kind']=='ResourceQuota')['spec']['hard']['persistentvolumeclaims'],'1')

    def test_encrypted_recovery(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            # Ephemeral fixture only. No real identity or repository credentials.
            sp.run(['age-keygen','-o',str(root/'fixture')],check=True,capture_output=True)
            with (root/'recipient').open('wb') as output:
                sp.run(['age-keygen','-y',str(root/'fixture')],stdout=output,check=True)
            for kind,names in backup.PARTS.items():
                for name in names:
                    (root/name).write_text('synthetic '+name)
                bundle=root/kind
                ref=backup.export(kind,root,bundle,root/'recipient')
                with self.assertRaises(ValueError):
                    backup.verify(kind,bundle,'0'*64)
                recovered=root/(kind+'-copy')
                backup.restore(kind,bundle,recovered,root/'fixture',ref)
                for name in names:
                    self.assertEqual((root/name).read_bytes(),(recovered/name).read_bytes())
                with self.assertRaises(FileExistsError):
                    backup.restore(kind,bundle,recovered,root/'fixture',ref)
                (bundle/(names[0]+'.age')).write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    backup.verify(kind,bundle,ref)

    def test_pipeline_overlay(self):
        base=yaml.safe_load((APP/'.gitlab-ci.yml').read_text())
        overlay=yaml.safe_load((APP/'ci/openstack.yml').read_text())
        self.assertEqual(overlay['include'][0]['local'],'/.gitlab-ci.yml')
        self.assertEqual(base['production']['rules'][0]['when'],'manual')
        self.assertEqual(overlay['production']['needs'],['publish','staging'])
        contract=json.loads((APP/'ci/promotion.json').read_text())
        self.assertEqual(contract['production']['needs'],overlay['production']['needs'])
        self.assertEqual(contract['production']['when'],base['production']['rules'][0]['when'])
        self.assertEqual(contract['staging']['needs'],base['.deploy']['needs'])
        self.assertNotEqual(overlay['production']['tags'],overlay['staging']['tags'])
        self.assertIn('--exit-code 1',overlay['.trivy']['script'][0])
        self.assertEqual(len(overlay['publish']['before_script']),2)

    def test_promote(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'ci').mkdir()
            rollout=APP/'ci/rollout.sh'
            if rollout.exists():
                (root/'ci/rollout.sh').write_bytes(rollout.read_bytes())
            for name,body in {'helm':'''case "$1" in
                 list) echo "${RELEASES-[]}" ;;
                 upgrade) echo helm >> calls; exit "${HELM_RC:-0}" ;;
                 *) exit 99 ;;
                 esac''',
                 'kubectl':'printf "%s\\n" "$BACKEND_IMAGE" "${ACTUAL:-$FRONTEND_IMAGE}"',
                 'git':'echo "${HEAD_SHA:-abc}"',
                 'ci/smoke.sh':'echo smoke >> calls; exit "${SMOKE_RC:-0}"'}.items():
                path=root/name
                path.write_text('#!/bin/bash\n'+body+'\n')
                path.chmod(0o700)
            env=dict(PATH=tmp+':/usr/bin',CI_REGISTRY_IMAGE='registry.example/app',
                     CI_COMMIT_REF_PROTECTED='true',CI_DEFAULT_BRANCH='main',CI_COMMIT_BRANCH='main',
                     CI_PIPELINE_ID='123',CI_COMMIT_SHA='abc',CI_COMMIT_SHORT_SHA='abc')
            for component in ['backend','frontend']:
                env[component.upper()+'_IMAGE']=env['CI_REGISTRY_IMAGE']+'/'+component+'@sha256:'+'a'*64
            (root/'images.env').write_text('BACKEND_IMAGE={BACKEND_IMAGE}\nFRONTEND_IMAGE={FRONTEND_IMAGE}\n'.format(**env))
            def run(target,**extra):
                (root/'calls').write_text('')
                result=sp.run(['bash',str(APP/'ci/promote.sh'),target],cwd=root,
                              env=dict(env,ENVIRONMENT=target,**extra),capture_output=True)
                return result.returncode,(root/'calls').read_text().splitlines()
            self.assertNotEqual(run('production')[0],0)
            self.assertEqual(run('staging'),(0,['helm','smoke']))
            self.assertEqual(run('production'),(0,['helm','smoke']))
            status,calls=run('production',RELEASES='[{"status":"failed","revision":1}]')
            self.assertNotEqual(status,0)
            self.assertEqual(calls,[])
            for patch in [dict(HEAD_SHA='old'),dict(CI_PIPELINE_ID='9'),dict(CI_COMMIT_REF_PROTECTED='false'),
                          dict(BACKEND_IMAGE='registry.example/app/backend@sha256:bad')]:
                status,calls=run('production',**patch)
                self.assertNotEqual(status,0)
                self.assertEqual(calls,[])
            self.assertEqual(run('production',HELM_RC='3'),(3,['helm']))
            self.assertEqual(run('production',SMOKE_RC='1'),(1,['helm','smoke']))
            self.assertNotEqual(run('production',ACTUAL='wrong')[0],0)
