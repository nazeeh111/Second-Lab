"""Coordinator for reviewed local policies. Run outside entrants' workspaces."""
import sys
import json
import subprocess
from pathlib import Path

import bench
from evaluator import (ARMS, RIGS, RULE, digest, filehash, keys, now, read, require,
                       score, validate, validate_plan, write, stamp)

def invoke(arm, method, *args):
    child = subprocess.run([sys.executable, '-E', '-P', 'invoke.py', arm, method],
                           input=json.dumps(args), capture_output=True, text=True, timeout=60)
    require(child.returncode==0,child.stderr)
    return json.loads(child.stdout)

COMMON = ('run.py','invoke.py','GENERATION.md','tolerance.py','TASK.md','evaluator.py','bench.py','physics.py','entrants/native.py',
          'entrants/xfactor.py','requirements.txt','PROTOCOL.md','raw/drive.wav')

def sources(mode):
    return {p:filehash(p) for p in COMMON+(('reference.py',) if mode=='simulation' else ())}

def make_plan(tasks,starts=None):
    mode = 'simulation' if starts is None else 'physical'
    if starts is not None:
        keys(starts,tasks)
        bench.check_stock(starts,{})
        used=set()
        for c,t in tasks.items():
            t['start']['y']=bench.audit(starts[c],used)
    choices={}
    for c,t in tasks.items():
        choices[c]={a:invoke(a,'choose',t)
                    for a in ARMS}
    plan=dict(created=now(),mode=mode,sources=sources(mode),rules=RULE,starts=starts,
              tasks=tasks,choices=choices)
    validate_plan(plan)
    return plan

def seal(plan, expected, histories, captures=None, order=None):
    require(digest(plan)==expected and plan['sources']==sources(plan['mode']),'plan or policy changed')
    validate_plan(plan)
    keys(histories,plan['tasks'])
    cases={}
    for c,t in plan['tasks'].items():
        keys(histories[c], set(plan['choices'][c].values()))
        cases[c]={}
        for p,h in histories[c].items():
            responses={}
            for a in ARMS:
                responses[a]=invoke(a,'predict',t,h)
            cases[c][p]=dict(history=h,responses=responses)
    lock=dict(plan=plan,created=now(),cases=cases,captures=captures,schedule_sha256=digest(order))
    validate(lock)
    return lock

def simulate(out):
    import reference as ref
    tasks=read('public/tasks.json')
    require(tasks==ref.tasks(),'reference input changed')
    plan=make_plan(tasks)
    write(out/'plan.json',plan)
    histories={c:{p:dict(id=p,**ref.obs(c,p,t['probes'][p]))
                  for p in sorted(set(plan['choices'][c].values()))} for c,t in tasks.items()}
    lock=seal(read(out/'plan.json'),digest(plan),histories)
    publish(out,lock)
    # First generation of target curves is downstream of the written commitment.
    cases={c:{rig:{k:[ref.obs(c,k,g,rig,i)['y'] for i in range(RULE['replicates'])]
                    for k,g in t['targets'].items()} for rig in RIGS} for c,t in tasks.items()}
    truth=dict(mode='simulation',created=now(),lock=digest(lock),cases=cases)
    write(out/'outcomes.json',truth)
    result=score(read(out/'lock.json'),read(out/'outcomes.json'),digest(lock))
    write(out/'scores.json',result)
    print(plan['choices'])

def publish(out,lock):
    write(out/'lock.json',lock)
    write(out/'receipt.json',dict(created=lock['created'],sha256=digest(lock),
                                  plan_sha256=digest(lock['plan']),mode=lock['plan']['mode']))
    print('Lock',digest(lock))

def main(command,folder,*args):
    out=Path(folder)
    if command in ('simulate','plan'):
        out.mkdir(parents=True,exist_ok=False)
    if command=='simulate':
        simulate(out)
    elif command=='plan':
        tasks,starts=args
        plan=make_plan(read(tasks),read(starts))
        require(all(stamp(r['end'])<stamp(plan['created']) for r in plan['starts'].values()),'start time')
        write(out/'plan.json',plan)
        print('Plan',digest(plan),plan['choices'])
    elif command=='seal':
        expected,path=args
        plan=read(out/'plan.json')
        require(digest(plan)==expected and plan['mode']=='physical','wrong plan')
        records=read(path)
        used=set()
        for rec in plan['starts'].values():
            bench.audit(rec,used)
        hs=bench.observations(plan,records,used)
        order=bench.schedule(plan)
        lock=seal(plan,expected,hs,records,order)
        require(all(stamp(r['end'])<stamp(lock['created']) for d in records.values() for r in d.values()),'probe time')
        write(out/'order.json',order)
        publish(out,lock)
    else:
        raise SystemExit('simulate NEW_DIR | plan NEW_DIR TEMPLATE STARTS | seal DIR PLAN_HASH PROBES')

if __name__=='__main__':
    main(*sys.argv[1:])
