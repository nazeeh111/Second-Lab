"""Public simulation. Only the coordinator uses this module."""
import numpy as np

F = np.arange(80, 521, 5)
START = [7,20,500]
PROBES = dict(p1=[7,4,500],p2=[7,48,500],p3=[9,20,500],p4=[7,20,350],p5=[5,10,500])
TARGETS = dict(short=[7,8,500],long=[7,34,500],wide=[9,12,500],volume=[7,20,400])

def obs(case, key, g, rig="A", rep=0):
    rng = np.random.default_rng([4911, ord(case), sum(map(ord,key)), ord(rig), rep])
    r,l,v = g
    # The same reference inertance at the anchor, different length dependence.
    a, q = {"J":(1.65,8.5),"K":(0,10.0),"M":(1.25,7.5)}[case]
    length = (l+a*r)*31.9/(20+7*a)
    f = 343/(2*np.pi)*np.sqrt(np.pi*(r/1000)**2/(v*1e-6*length/1000))
    b = rig=="B"
    f *= 1 + rng.normal(0,.006) - b*.009
    q *= (r/7)**.35 * (l/20)**.08 * (1+rng.normal(0,.04)-.06*b)
    x = F/f
    y = -10*np.log10((1-x*x)**2+(x/q)**2)
    y += rng.normal(0,.26)+b*(.45-.002*(F-200))+rng.normal(0,.08,len(F))
    return dict(g=g,y=y.round(5).tolist())

def tasks():
    return {c:dict(hz=F.tolist(),start=obs(c,'start',START),probes=PROBES,targets=TARGETS)
            for c in "JKM"}

if __name__ == '__main__':
    import json
    print(json.dumps(tasks(),indent=2))
