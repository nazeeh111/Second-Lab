"""Bundle precisely the arXiv inputs. Build only from the extracted archive."""
import argparse
import gzip
import io
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from evaluator import filehash, require

FILES = ('main.tex', 'data.tex', 'response.pdf', 'paired.pdf')
ISSUES = ('Overfull', 'Undefined control sequence', 'There were undefined references',
          'There were undefined citations', 'Missing character:', 'multiply defined',
          'Citation .* undefined', 'Reference .* undefined', 'Fatal error')


def pack(root):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', filename='', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w', format=tarfile.USTAR_FORMAT) as out:
            for name in FILES:
                src = root / name
                require(src.is_file() and not src.is_symlink(), 'expected regular source file')
                payload = src.read_bytes()
                member = tarfile.TarInfo(name)
                member.size = len(payload)
                member.mode = 0o644
                out.addfile(member, io.BytesIO(payload))
    return buf.getvalue()


def build(archive, destination, cached=False):
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive, 'r:gz') as bundle:
        require(tuple(bundle.getnames()) == FILES and all(m.isfile() for m in bundle),
                'unexpected archive contents')
        bundle.extractall(destination, filter='data')
    require(pack(destination) == archive.read_bytes(), 'archive round trip')
    flags = ['-C'] if cached else []
    subprocess.run(['tectonic', '--untrusted', '--keep-logs', *flags, 'main.tex'],
                   cwd=destination, check=True)
    log = (destination / 'main.log').read_text(errors='replace')
    errors = [line for line in log.splitlines() if re.search('|'.join(ISSUES), line)]
    require(not errors, '\n'.join(errors))
    return destination / 'main.pdf'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cached', action='store_true', help='use the local Tectonic bundle only')
    parser.add_argument('--verify', action='store_true', help='check the existing archive without replacing it')
    parser.add_argument('--root', type=Path, default=Path('paper'))
    args = parser.parse_args()
    root = args.root
    package = root / 'source.tar.gz'
    if not args.verify:
        package.write_bytes(pack(root))
    require(package.read_bytes() == pack(root), 'bundle differs from source')
    Path('work').mkdir(exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix='paper-', dir='work')) / 'source'
    pdf = build(package, destination, args.cached)
    if not args.verify:
        shutil.copyfile(pdf, root / 'paper.pdf')
    print(f'Verified source {filehash(package)}\nCompiled {pdf}')


if __name__ == '__main__':
    main()
