"""Regression tests, including an ephemeral, entirely artificial 43-kit rehearsal."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

import audio_fixture
import bench
import run
import replay
from evaluator import read,write,digest,filehash,score,validate,ARMS
from physics import alternatives,response,rms
from tolerance import limits

class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Path('work').mkdir(exist_ok=True)
        cls.lock=replay.committed()
        cls.truth=replay.practice(cls.lock)
        cls.expected=replay.SL1
        cls.t=cls.lock['plan']['tasks']['J']

    def test_release(self):
        self.assertEqual(run.sources('simulation'),self.lock['plan']['sources'])
        result=score(self.lock,self.truth,self.expected)
        replay.compare(result,read('release/scores.json'))
        self.assertEqual(len(result['rows']),48)
        self.assertEqual({row['cost'] for row in result['rows']},{1})
        self.assertEqual(len(self.lock['cases']['J']),2)

    def test_tamper(self):
        bad=deepcopy(self.lock)
        bad['cases']['J']['p1']['responses']['native']['curves']['A']['wide']['mu'][0]+=1
        with self.assertRaisesRegex(ValueError,'commitment'):
            score(bad,self.truth,self.expected)
        for x in [0,-1,False,None,1e9,float('nan')]:
            bad['cases']['J']['p1']['responses']['native']['curves']['A']['wide']['sd'][2]=x
            with self.assertRaises(ValueError):
                validate(bad)
        bad=deepcopy(self.lock)
        bad['plan']['choices']['J']['design']='short'
        with self.assertRaisesRegex(ValueError,'illegal probe'):
            validate(bad)
        bad=deepcopy(self.truth)
        bad['cases']['M']['B']['volume'].pop()
        with self.assertRaisesRegex(ValueError,'replicate'):
            score(self.lock,bad,self.expected)
        for k,v in [('mode','physical'),('created',self.lock['created'])]:
            with self.assertRaises(ValueError):
                score(self.lock,dict(self.truth,**{k:v}),self.expected)

    def test_limits(self):
        a,b=alternatives(self.t,self.t['probes']['p1'])
        self.assertAlmostEqual(rms(a-b),12.03876,4)
        self.assertLess(rms(alternatives(self.t,self.t['start']['g'])[0]-self.t['start']['y']),.09)
        u=(a-b)/rms(a-b)
        z=np.arange(10)-4.5
        for sd,expected in [(1.,True),(2.,False)]:
            builds=a+np.outer(z/z.std(ddof=1)*sd,u)
            result=limits(self.t,'p1',builds,1.)
            self.assertAlmostEqual(result['projected_sd_db'],sd)
            self.assertEqual(result['pass_screen'],expected)

    def test_exchange_backwards(self):
        for p,row in reversed(self.lock['cases']['J'].items()):
            for a in ARMS:
                actual=run.invoke(a,'predict',self.t,row['history'])
                replay.compare(actual,row['responses'][a])

    def test_audio(self):
        rec=read('raw/synthetic/record.json')
        y=bench.audit(rec,set())
        self.assertLess(rms(y-response(bench.HZ,170,8)),.01)
        with self.assertRaisesRegex(ValueError,'synthetic'):
            bench.check_stock({'case':rec},{})
        with tempfile.TemporaryDirectory(dir='work',ignore_cleanup_errors=True) as folder:
            path=Path(folder)/'bad.wav'
            for clip,reason in [(True,'clipped'),(False,'drift')]:
                audio_fixture.synth(path,2,16,clip)
                rec['post']=str(path)
                rec['sha256']['post']=filehash(path)
                with self.assertRaisesRegex(ValueError,reason):
                    bench.audit(rec,set())

    def test_mock_physical_path(self):
        # No resulting manifests are retained or used for any reported score.
        clock=datetime(2000,1,1,tzinfo=timezone.utc)
        def tick():
            nonlocal clock
            clock+=timedelta(minutes=1)
            return clock.isoformat()
        with tempfile.TemporaryDirectory(dir='work',ignore_cleanup_errors=True) as folder, patch.object(run,'now',tick):
            root=Path(folder)
            def capture(i,rig,source=False):
                paths={}
                for j,role in enumerate(('pre','cell','post')):
                    path=root/f'{i}-{role}.wav'
                    audio_fixture.synth(path,response(bench.HZ,170,8) if j==1 else 0,3*i+j)
                    paths[role]=str(path)
                return dict(**paths,sha256={k:filehash(p) for k,p in paths.items()},
                            begin=tick(),end=tick(),kit=f'mock{i}',instrument=rig,
                            operator='O1' if source else 'O2',temperature_C=20,rh_percent=45)
            plan=run.make_plan(read('public/hardware.json'),{'R1':capture(0,'A',True)})
            probes={'R1':{p:capture(i,'A',True) for i,p in enumerate(set(plan['choices']['R1'].values()),1)}}
            dup=deepcopy(probes)
            dup['R1']['p1']['kit']='mock0'
            with self.assertRaisesRegex(ValueError,'duplicate source kit'):
                bench.observations(plan,dup,set())
            hs=bench.observations(plan,probes,set())
            rows=bench.schedule(plan)
            self.assertEqual(len(rows),40)
            lock=run.seal(plan,digest(plan),hs,probes,rows)
            recs={r['ticket']:capture(i,r['rig']) for i,r in enumerate(rows,5)}
            truth=dict(mode='physical',lock=digest(lock),created=tick(),schedule=rows,records=recs)
            truth['cases']=bench.physical_cases(lock,rows,recs,truth['created'])
            self.assertEqual(len(score(lock,truth,digest(lock))['rows']),16)
            with self.assertRaisesRegex(ValueError,'order'):
                bench.physical_cases(lock,rows[::-1],recs,tick())
            recs[rows[0]['ticket']]['operator']='O1'
            with self.assertRaisesRegex(ValueError,'independent'):
                bench.physical_cases(lock,rows,recs,tick())

if __name__=='__main__':
    Path('work').mkdir(exist_ok=True)
    unittest.main(verbosity=2)
