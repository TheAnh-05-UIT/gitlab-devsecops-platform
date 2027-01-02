import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from uuid import uuid4

import apply_storage as app


class ApplyStorage(unittest.TestCase):
    def test_only_exact_plan_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plan = root/'storage.plan'
            plan.write_bytes(b'fixture')
            state = root/'storage.tfstate'
            with patch.multiple(app, WORK=root, ATTEMPT=root/'execution', STATE=state,
                                PLAN=plan, SHA=app.digest(plan), local_checks=Mock(),
                                ssh=Mock(), baseline=Mock(), snapshot=Mock(),
                                refresh=Mock(return_value={'cinder':{'gigabytes':{}},'observed':'fixture'})), \
                    patch.object(app.sp, 'run') as run:
                run.return_value.returncode = 0
                app.first_apply(None)
                self.assertEqual(run.call_args.args[0], ['terraform','apply','-input=false',
                                 '-lock-timeout=30s','-parallelism=1',str(plan)])
                with self.assertRaises(ValueError):
                    app.first_apply(None)
                run.assert_called_once()

    def test_drift_rejects_before_apply(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.multiple(app, WORK=root, ATTEMPT=root/'execution', ssh=Mock(),
                                baseline=Mock(), refresh=Mock(side_effect=ValueError)), \
                    patch.object(app.sp, 'run') as run:
                with self.assertRaises(ValueError):
                    app.first_apply(None)
                run.assert_not_called()

    def test_volume_identity_and_reserve(self):
        ids = {k:str(uuid4()) for k in app.SIZES}
        hosts = {k:dict(volumes=[dict(device='/dev/vda',id=str(uuid4()))], data_volumes=[],security_groups=[])
                 for k in app.SERVERS}
        cinder = {k:dict(used=n,reserved=0) for k,n in
                  [('volumes',5),('volumes_ssd',5),('gigabytes_ssd',140)]}
        cinder['gigabytes'] = dict(used=140,free=10,limit=150,reserved=0)
        report = dict(project_id=app.PROJECT, hosts=hosts, cinder=cinder,
                      cinder_zones={'az-03':True}, ssd_types=[app.SSD],
                      network_id='network',subnet_id='subnet',router_id='router')
        with patch.object(app,'baseline',return_value=copy.deepcopy(report)):
            for alias, uid in ids.items():
                hosts[alias]['data_volumes'] = [uid]
                hosts[alias]['volumes'].append(dict(device='/dev/vdb', id=uid, bootable=False,
                    volume_type='ssd', cinder_zone='az-03', size=app.SIZES[alias]))
            app.volumes(report,ids)
            for bad in [dict(gitlab=ids['k3s'],k3s=ids['gitlab']),dict(ids,runner=str(uuid4()))]:
                with self.assertRaises(ValueError):
                    app.volumes(report,bad)
            cinder['gigabytes']['free'] = 9
            with self.assertRaises(ValueError):
                app.volumes(report,ids)
