"""Custodian utilities. WAV paths in manifests are relative to the project root."""
import sys
import wave
import secrets
from pathlib import Path
import numpy as np
from evaluator import (RULE, RIGS, read, write, digest, filehash, require, keys, stamp)

HZ = np.arange(80,521,5)
RATE = 48000

def stimulus(path):
    bins = np.zeros(RATE//2+1,complex)
    j = np.arange(len(HZ))
    bins[HZ] = np.exp(1j*np.pi*j*(j-1)/len(j))
    y = np.fft.irfft(bins)
    pcm = np.round(y/max(abs(y))*6400).astype('<i2')
    with open(path,'xb') as output, wave.open(output,'wb') as w:
        w.setparams((1,2,RATE,0,'NONE',''))
        w.writeframes(np.tile(pcm,6).tobytes())

def transfer(path):
    with wave.open(str(path),'rb') as w:
        require(w.getparams()[:4]==(2,2,RATE,6*RATE),'need six synchronized seconds, 48 kHz stereo PCM16')
        raw = np.frombuffer(w.readframes(6*RATE),'<i2').astype(float)/32768
    require(len(raw)==12*RATE and np.max(abs(raw))<.98,'short or clipped')
    spectrum = np.fft.rfft(raw.reshape(6,RATE,2)[2:],axis=1)*2/RATE
    bins = abs(spectrum[:,HZ,:])
    noise = np.sqrt(np.mean(abs(spectrum[:,HZ+1,:])**2,axis=0))
    require(np.all(bins.mean(0)>np.maximum(10*noise,1e-5)),'weak signal or unsynchronized clock')
    ratio = 20*np.log10(bins[:,:,1]/bins[:,:,0])
    require(ratio.std(0).max()<=.4,'unstable periods')
    return ratio.mean(0)

def audit(rec, used, after=None):
    require(rec['operator'] and rec['kit'] and rec['instrument'],'missing hardware or operator')
    require(19<=rec['temperature_C']<=21 and 30<=rec['rh_percent']<=70,'ambient')
    start, end = stamp(rec['begin']),stamp(rec['end'])
    require(18 <= (end-start).total_seconds() <= 900 and
            (after is None or stamp(after)<start),'capture time')
    curves=[]
    for role in ['pre','cell','post']:
        path = rec[role]
        h = filehash(path)
        require(h==rec['sha256'][role] and h not in used,'changed or reused WAV')
        used.add(h)
        curves.append(transfer(path))
    a,y,b = curves
    require(max(abs(a-b))<=.5,'calibration drift')
    return (y-(a+b)/2).round(6).tolist()

def schedule(plan):
    rng=secrets.SystemRandom()
    # Complete randomized blocks, each entry calls for a different kit.
    rows=[]
    for block in range(RULE['replicates']):
        group=[dict(ticket=secrets.token_hex(8),block=block+1,case=c,rig=rig,target=k,g=g)
               for c,t in plan['tasks'].items() for k,g in t['targets'].items() for rig in RIGS]
        rng.shuffle(group)
        rows.extend(group)
    return rows

def check_stock(starts,captures):
    records=list(starts.values())+[rec for row in captures.values() for rec in row.values()]
    require(len({r['kit'] for r in records})==len(records),'duplicate source kit')
    require(not any(r.get('synthetic') for r in records),'synthetic source')

def observations(plan, captures, used):
    check_stock(plan['starts'],captures)
    keys(captures,plan['tasks'])
    histories={}
    for c,row in captures.items():
        keys(row,set(plan['choices'][c].values()))
        histories[c]={}
        for p,rec in row.items():
            start=plan['starts'][c]
            require(rec['operator']==start['operator'] and rec['instrument']==start['instrument'],'probe rig')
            histories[c][p]=dict(id=p,g=plan['tasks'][c]['probes'][p],y=audit(rec,used,plan['created']))
    return histories

def physical_cases(lock, rows, records, before):
    plan=lock['plan']
    require(digest(rows)==lock['schedule_sha256'],'wrong run order')
    used=set()
    operators, instruments, kits=set(),set(),set()
    for c,rec in plan['starts'].items():
        require(audit(rec,used)==plan['tasks'][c]['start']['y'] and stamp(rec['end'])<stamp(plan['created']),'start')
        operators.add(rec['operator'])
        instruments.add(rec['instrument'])
        kits.add(rec['kit'])
    require(len(instruments)==1 and len(operators)==1,'source bench')
    for c,hs in observations(plan,lock['captures'],used).items():
        for p,h in hs.items():
            rec=lock['captures'][c][p]
            require(h==lock['cases'][c][p]['history'] and stamp(rec['end'])<stamp(lock['created']),'probe')
            kits.add(rec['kit'])
    cases={c:{r:{k:[] for k in t['targets']} for r in RIGS} for c,t in plan['tasks'].items()}
    keys(records,[r['ticket'] for r in rows])
    last=lock['created']
    second=set()
    other=set()
    for row in rows:
        rec=records[row['ticket']]
        require(not rec.get('synthetic') and rec['kit'] not in kits and rec['operator'] not in operators,'fresh kit and independent operator required')
        kits.add(rec['kit'])
        second.add(rec['operator'])
        require((rec['instrument'] in instruments)==(row['rig']=='A'),'apparatus')
        if row['rig']=='B':
            other.add(rec['instrument'])
        require(row['g']==plan['tasks'][row['case']]['targets'][row['target']],'target')
        y=audit(rec,used,last)
        last=rec['end']
        cases[row['case']][row['rig']][row['target']].append(y)
    require(len(second)==len(other)==1 and stamp(last)<stamp(before),'operator, rig B or clock')
    return cases

def verify_physical(lock,truth):
    require(filehash(__file__)==lock['plan']['sources']['bench.py'],'bench changed')
    require(physical_cases(lock,truth['schedule'],truth['records'],truth['created'])==truth['cases'],'raw mismatch')

if __name__=='__main__':
    command,*args=sys.argv[1:]
    if command=='stimulus':
        stimulus(*args)
    elif command=='audit':
        print(audit(read(args[0]),set()))
    elif command=='collect':
        sealed,expected,order,records,dest=args
        from evaluator import now,validate
        lock=read(sealed)
        require(digest(lock)==expected and lock['plan']['mode']=='physical','wrong commitment')
        validate(lock)
        truth=dict(mode='physical',lock=expected,schedule=read(order),records=read(records),created=now())
        truth['cases']=physical_cases(lock,truth['schedule'],truth['records'],truth['created'])
        write(dest,truth)
    else:
        raise SystemExit('use stimulus WAV | audit RECORD | collect LOCK HASH ORDER RECORDS OUT')
