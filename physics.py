"""Two public baseline policies. SI at the frequency boundary, dB thereafter."""
import numpy as np

def natural(g, alpha):
    r, length, volume = g
    return 343/(2*np.pi)*np.sqrt(np.pi*(r*1e-3)**2/(volume*1e-6*(length+alpha*r)*1e-3))

def response(hz, f, q):
    x = np.asarray(hz)/np.asarray(f)[...,None]
    return -10*np.log10((1-x*x)**2 + (x/np.asarray(q)[...,None])**2)

def fit(hz, y):
    # Profile out the sensor offset and refine frequency and damping jointly.
    f = float(hz[np.argmax(y)])
    q = 9
    for df,dq in [(30,8),(2,.55),(.15,.05),(.01,.004)]:
        fs = np.linspace(f-df,f+df,41)[:,None]
        qs = np.linspace(q-dq,q+dq,41)[None,:]
        diff = y - response(hz,fs,qs)
        i,j = np.unravel_index(np.argmin(diff.var(-1)),diff.shape[:2])
        f,q,b = fs[i,0],qs[0,j],diff[i,j].mean()
    return float(f),float(q),float(b)

def fc(g, start, f, a):
    return f * natural(g,a)/natural(start,a)

def alternatives(task, g):
    f,q,b = fit(task['hz'],task['start']['y'])
    return np.array([b+response(task['hz'],fc(g,task['start']['g'],f,a),q)
                     for a in (0,1.7)])

def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))

def choose(task, arm):
    if arm == 'design':
        # Discrete T-optimal design for two frozen local alternatives.
        return max(task['probes'],key=lambda p:rms(np.diff(alternatives(task,task['probes'][p]),axis=0)))
    # Measurement with the greatest sensitivity to radius-dependent inertance
    # at constant physical plate length (keeps axial tube losses comparable).
    r,l,v = task['start']['g']
    return max(task['probes'],key=lambda k:abs(task['probes'][k][0]-r)
               if task['probes'][k][1:]==[l,v] else -1)

def predict(task, h, arm):
    hz, anchor = task['hz'],task['start']['g']
    f,q,b = fit(hz,task['start']['y'])
    fh,qh,bh = fit(hz,h['y'])
    # Known-correction family with a point mass on the original model.
    if arm=='physics':
        a = np.arange(0,2.501,.025)
        prior = .6*np.exp(-.5*((a-1.55)/.38)**2)
        prior = prior/prior.sum()*.65
        prior[0] += .35
    else:
        a,prior = np.array([0,1.7]), np.array([.5,.5])
    residual = np.log(fh/fc(h['g'],anchor,f,a))
    logp = np.log(prior) - .5*(residual/.014)**2
    w = np.exp(logp-logp.max())
    w /= w.sum()
    out = {'revision':f"Probe f0={fh:.3f} Hz vs anchor {f:.3f} Hz. "
           f"Posterior mass at zero {w[0]:.4f}, mean added radii {w@a:.3f}. "
           "Update scale from both measurements and average candidate curves.",'curves':{}}
    for rig in 'AB':
        curves = out['curves'][rig] = {}
        for key,g in task['targets'].items():
            freq = fc(g,anchor,f,a)*np.exp(residual/2)
            # Moment match over end correction, setup detuning and loss.
            stack = []
            for z in [-1,1]:
                for u in [-1,1]:
                    stack.append((b+bh)/2 + response(hz, freq*(1+z*(.011 if rig=='A' else .017)),
                                                      (q+qh)/2*(1+.11*u)))
            mu = w@np.mean(stack,axis=0)
            sd = np.sqrt(w@np.mean((stack-mu)**2,axis=0)+(.42 if rig=='A' else .78)**2)
            curves[key] = dict(mu=mu.tolist(),sd=sd.tolist())
    return out
