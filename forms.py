"""Prepare SL1-P manifests offline. This utility cannot authorize or score a round."""
import argparse
from pathlib import Path

from custody import CHECKS, RECORD, ROLES, code, under_private
from evaluator import RIGS, RULE, filehash, keys, read, require, write


def bracket(g, kit=None):
    return {**dict.fromkeys(RECORD), 'g': g, 'kit': kit, 'sha256': dict.fromkeys(ROLES)}


def blank(kind, tickets=None):
    """All measurement and confirmation fields are initially unset."""
    task = read('public/hardware.json')['R1']
    anchor = task['start']['g']
    def log():
        return dict(file=None, sha256=None)
    if kind == 'intake':
        require(tickets is None, 'intake has no tickets')
        return dict(pilots={rig: dict(anchor=bracket(anchor),
                    rebuilds=[bracket(task['probes']['p1']) for _ in range(10)],
                    checks=dict.fromkeys(CHECKS), log=log()) for rig in RIGS},
                    start=bracket(anchor), stock=dict(probes=[None]*len(task['probes']),
                    targets={k: [None]*(len(RIGS)*RULE['replicates']) for k in task['targets']}))
    require(type(tickets) is list and tickets, 'a local redacted ticket deck is required')
    if kind == 'probes':
        probes = {}
        for item in tickets:
            keys(item, ('probe','kit','g'))
            probe = item['probe']
            require(probe not in probes and item['g'] == task['probes'].get(probe),
                    'probe geometry or duplicate')
            probes[probe] = bracket(item['g'], code(item['kit']))
        return {'R1': probes}
    require(kind == 'delivery', 'unknown manifest')
    count = len(RIGS)*len(task['targets'])
    require(len(tickets) == count*RULE['replicates'], 'ticket count')
    by_block = set()
    records = {}
    kits = set()
    for pos, item in enumerate(tickets):
        keys(item, ('block','ticket','rig','kit','g'))
        key = (item['block'], item['rig'], tuple(item['g']))
        require(item['block'] == 1 + pos // count and item['rig'] in RIGS and
                item['g'] in task['targets'].values() and key not in by_block, 'bad block')
        by_block.add(key)
        ticket, kit = code(item['ticket']), code(item['kit'])
        require(ticket not in records and kit not in kits, 'duplicate ticket or kit')
        kits.add(kit)
        records[ticket] = bracket(item['g'], kit)
    return dict(records=records, sentinels={
        str(b+1): {phase: {r:bracket(anchor) for r in RIGS} for phase in ('before','after')}
        for b in range(RULE['replicates'])}, log=log(), no_unresolved_failures=None)


def hashes(obj):
    """Populate only missing file digests. Never silently refresh a changed file."""
    if isinstance(obj, list):
        return sum(hashes(x) for x in obj)
    if not isinstance(obj, dict):
        return 0
    if 'sha256' not in obj:
        return sum(hashes(x) for x in obj.values())
    if 'file' in obj:
        keys(obj, ('file','sha256'))
        digest = filehash(under_private(obj['file']))
        require(obj['sha256'] in (None,digest), 'log changed')
        obj['sha256'] = digest
        return 1
    keys(obj, RECORD)
    keys(obj['sha256'], ROLES)
    require(obj['synthetic'] is False, 'declare actual physical provenance first')
    for role in ROLES:
        path = under_private(obj[role])
        require(path.suffix.lower() == '.wav', 'use unedited WAVs')
        digest = filehash(path)
        require(obj['sha256'][role] in (None,digest), 'WAV changed')
        obj['sha256'][role] = digest
    return len(ROLES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest='kind',required=True)
    for kind in ('intake','probes','delivery','hashes'):
        p = command.add_parser(kind)
        if kind != 'intake':
            p.add_argument('source', help='private ticket file or filled manifest')
        p.add_argument('output', type=Path, help='new file under private/')
    args = parser.parse_args()
    root = Path('private')
    require(not root.is_symlink(), 'private root')
    root.mkdir(mode=0o700,exist_ok=True)
    require(root.stat().st_mode & 0o077 == 0, 'private/ must have mode 0700')
    require(args.output.resolve().is_relative_to(root.resolve()), 'write under private/')
    obj = None if args.kind == 'intake' else read(under_private(args.source))
    if args.kind == 'hashes':
        n = hashes(obj)
        require(n > 0, 'no file records')
        print(n, 'files hashed. Custody checks and signatures still required.')
    else:
        obj = blank(args.kind, obj)
    write(args.output,obj)


if __name__ == '__main__':
    main()
