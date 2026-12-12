"""Data-only evaluator. Supply the expected digest from outside the scoring directory."""
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import numpy as np

ARMS = ('native','xfactor','design','physics')
RIGS = ('A','B')
RULE = dict(version='SL1.0', budget=1, interval=.90, z=1.6448536269514722,
            primary='mean marginal Gaussian NLL, nats', replicates=5,
            weights='equal bins, replicates, targets, instruments and cases')

def require(ok, why):
    if not ok:
        raise ValueError(why)

def unique(pairs):
    require(len(dict(pairs))==len(pairs),'duplicate JSON key')
    return dict(pairs)

def read(path):
    return json.loads(Path(path).read_bytes(),object_pairs_hook=unique,
                      parse_constant=lambda v:require(False,'invalid number'))

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()

def filehash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path,x):
    with Path(path).open('xb') as f:
        f.write(canonical(x)+b'\n')

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def stamp(s):
    v = dt.datetime.fromisoformat(s)
    require(v.tzinfo is not None,'UTC offset missing')
    return v

def keys(obj,expected):
    require(isinstance(obj,dict) and set(obj)==set(expected),f'expected keys {list(expected)}')

def vector(x,n,lo=-150,hi=150):
    require(type(x)==list and len(x)==n and
            all(type(i) in (int,float) and math.isfinite(i) and lo<=i<=hi for i in x),'bad curve')
    return np.asarray(x,float)

def validate_plan(plan):
    require(plan['rules']==RULE and plan['mode'] in ('simulation','physical'),'rules or mode')
    require(plan['tasks'],'no tasks')
    keys(plan['choices'],plan['tasks'])
    for case,t in plan['tasks'].items():
        require(t['hz']==list(range(80,521,5)), 'grid')
        vector(t['start']['y'],len(t['hz']))
        geoms = [t['start']['g'],*t['probes'].values(),*t['targets'].values()]
        require(t['probes'] and t['targets'] and len(set(map(tuple,geoms)))==len(geoms),'reused geometry')
        for g in geoms:
            vector(g,3,.01,1e4)
        keys(plan['choices'][case],ARMS)
        for p in plan['choices'][case].values():
            require(p in t['probes'],'illegal probe')

def validate(lock):
    plan = lock['plan']
    validate_plan(plan)
    require(stamp(plan['created']) <= stamp(lock['created']), 'clock order')
    keys(lock['cases'],plan['tasks'])
    for case,t in plan['tasks'].items():
        data = lock['cases'][case]
        keys(data,set(plan['choices'][case].values()))
        n = len(t['hz'])
        for p,row in data.items():
            h = row['history']
            keys(h,['id','g','y'])
            require(h['id']==p and h['g']==t['probes'][p],'history mismatch')
            vector(h['y'],n)
            keys(row['responses'],ARMS)
            for pred in row['responses'].values():
                keys(pred,['revision','curves'])
                require(isinstance(pred['revision'],str) and pred['revision'].strip(),'missing revision')
                keys(pred['curves'],RIGS)
                for curves in pred['curves'].values():
                    keys(curves,t['targets'])
                    for dist in curves.values():
                        keys(dist,['mu','sd'])
                        vector(dist['mu'],n)
                        vector(dist['sd'],n,.02,60)

def metrics(y,mu,sd):
    err = np.asarray(y)-mu
    z = err/sd
    return [float(v) for v in (np.mean(np.log(sd)+.5*(math.log(2*math.pi)+z*z)),
             np.mean(err**2),np.mean(abs(z)<=RULE['z']),2*RULE['z']*np.mean(sd))]

def summary(stats):
    loss,mse,coverage,width = np.mean(stats,axis=0)
    return dict(nll=float(loss),rmse_db=float(np.sqrt(mse)),coverage90=float(coverage),
                width90_db=float(width))

def score(lock, truth, expected):
    require(digest(lock)==expected,'forecast commitment mismatch')
    validate(lock)
    plan = lock['plan']
    require(plan['sources']['evaluator.py']==filehash(__file__),'evaluator changed')
    require(truth['lock']==expected and truth['mode']==plan['mode'],'wrong outcome set')
    require(stamp(truth['created'])>stamp(lock['created']),'outcomes must follow forecasts')
    if plan['mode']=='physical':
        from bench import verify_physical
        verify_physical(lock,truth)
    keys(truth['cases'],plan['tasks'])
    rows = []
    for case,t in plan['tasks'].items():
        targets = truth['cases'][case]
        keys(targets,RIGS)
        for rig,actual in targets.items():
            keys(actual,t['targets'])
            for k,rep in actual.items():
                require(type(rep)==list and len(rep)==RULE['replicates'],'replicate count')
                for y in rep:
                    vector(y,len(t['hz']))
        for chooser,p in plan['choices'][case].items():
            for model,pred in lock['cases'][case][p]['responses'].items():
                stats = {}
                per_target = {}
                for rig in RIGS:
                    stats[rig] = []
                    per_target[rig] = {}
                    for k,d in pred['curves'][rig].items():
                        results = [metrics(y,d['mu'],d['sd']) for y in targets[rig][k]]
                        per_target[rig][k] = summary(results)
                        stats[rig].extend(results)
                a,b = summary(stats['A']),summary(stats['B'])
                rows.append(dict(case=case,chooser=chooser,interpreter=model,probe=p,cost=1,
                                 A=a,B=b,transfer_nll=b['nll']-a['nll'],by_target=per_target,
                                 **summary(stats['A']+stats['B'])))
    return dict(mode=truth['mode'],lock=expected,outcomes=digest(truth),rows=rows)

if __name__=='__main__':
    import sys
    _,sealed,outcomes,expected,destination = sys.argv
    write(destination,score(read(sealed),read(outcomes),expected))
