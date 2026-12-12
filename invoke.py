"""Single call for locally reviewed policies. Not an untrusted code sandbox."""
import json
import runpy
import sys

arm, method = sys.argv[1:]
args = json.load(sys.stdin)
agent = arm in ('native','xfactor')
policy = runpy.run_path(f'entrants/{arm}.py' if agent else 'physics.py')
if not agent:
    args.append(arm)
print(json.dumps(policy[method](*args),allow_nan=False))
