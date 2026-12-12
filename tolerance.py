"""Single fresh assembly, binary nearest-curve test. No iid-bin assumption."""
import sys
import numpy as np
from bench import audit
from evaluator import read, RULE, require
from physics import alternatives,rms

def limits(t, probe, repeats=None, bias_db=0.):
    a,b=alternatives(t,t['probes'][probe])
    d=rms(a-b)
    require(0 <= bias_db < d/2,'no discrimination margin')
    result=dict(rms_separation_db=d, worst_case_radius_db=d/2,
                bias_reserve_db=bias_db, max_projected_sd_db=(d/2-bias_db)/RULE['z'])
    if repeats is not None:
        require(len(repeats)==10,'need 10 independent pilot builds')
        y=np.asarray(repeats)
        u=(b-a)/d
        projection=np.mean((y-(a+b)/2)*u,axis=1)
        sd=float(projection.std(ddof=1))
        # Lower 5% quantile of chi-squared(9) = 3.325112843.
        upper=sd*np.sqrt(9/3.325112843)
        bias=min(rms(y.mean(0)-a),rms(y.mean(0)-b))
        result.update(projected_sd_db=sd,upper95_sd_db=float(upper),
                      closest_mean_rms_db=bias,
                      pass_screen=bool(upper<result['max_projected_sd_db'] and bias<=bias_db))
    return result

if __name__=='__main__':
    task=read('public/hardware.json')['R1']
    data=read(sys.argv[1])
    records=[data['anchor'],*data['rebuilds']]
    require(len(set(r['kit'] for r in records))==11 and
            len(set(r['instrument'] for r in records))==1,'use distinct kits on the same rig')
    used=set()
    task['start']['y']=audit(records[0],used)
    print(limits(task,'p1',[audit(rec,used) for rec in records[1:]],1.0))
