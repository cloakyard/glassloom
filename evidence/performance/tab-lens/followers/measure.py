"""Regrade timings, or run both tab followers against archived contact trajectories."""
import argparse
from pathlib import Path
import runpy
import shutil
from statistics import median
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
INPUT = runpy.run_path(str(HERE.parent / 'input/measure.py'))
ROOT, TABS = INPUT['ROOT'], INPUT['TABS']
BEFORE, AFTER = 'c42ee5a58', 'efbe7e0a9'
MOVES = 5794


def grade(name, rows):
    pairs = {}
    for row in rows.splitlines():
        task, *columns = row.split(',')
        run, order, version, count, ns = map(int, columns)
        key = task, run, version
        if (order != (run + version) % 2 or count != MOVES * 32
                or ns <= 0 or key in pairs):
            raise ValueError(f'Invalid pair in {name}: {row}')
        pairs[key] = ns / count
    if len(pairs) != 48:
        raise ValueError(f'Incomplete timings in {name}')
    for task in ('input', 'paired'):
        old, new = ([pairs[task, run, v] for run in range(2, 14)] for v in (0, 1))
        ratios = [a / b for a, b in zip(old, new)]
        print(f'{name} {task} {median(old):.2f} → {median(new):.2f} ns per movement, '
              f'{median(ratios):.3f}× paired ({min(ratios):.3f}–{max(ratios):.3f}), '
              f'faster in {sum(r > 1 for r in ratios)}/12')


def source(revision, path):
    return subprocess.check_output(
        ['git', 'show', f'{revision}:crates/glassloom/src/{path}.rs'], cwd=ROOT, text=True)


def replay(work, profile, check):
    for path in ('spring', 'navigation/lens'):
        if source(BEFORE, path) != source(AFTER, path):
            raise ValueError(f'Expected identical {path} at both revisions')
    (work / 'spring.rs').write_text(source(BEFORE, 'spring'))
    lens = source(BEFORE, 'navigation/lens')
    # Omit drawing and window wiring. Keep production GPUI geometry and hit tests.
    start = lens.index('/// Optical size')
    hit = lens.index('// The floating lens', start)
    frame = lens.index('#[derive(Clone, Copy, Debug, PartialEq)]', hit)
    bar = lens.index('pub(super) struct BarLens', frame)
    for name, rev in [('before', BEFORE), ('after', AFTER)]:
        folder = work / name
        folder.mkdir()
        (folder / 'mod.rs').write_text(
            'use super::*; mod elasticity; use elasticity::*;\n'
            + lens[start:hit] + lens[frame:bar] + '\ninclude!("../run.rs");')
        sample = 'fn sample(self, now: Instant) -> GlassSpringSample'
        code = INPUT['replace_once'](source(rev, 'navigation/elasticity'), sample,
                                     'pub(super) ' + sample)
        (folder / 'elasticity.rs').write_text(code)
    for file in ('bench.rs', 'run.rs'):
        shutil.copy(HERE / file, work)
    gpui, = profile.rglob('libgpui-*.rlib')
    paths = {p.parent for p in profile.rglob('lib*.*')}
    subprocess.run(['rustc', '--edition=2024', '-O', 'bench.rs', '--extern', f'gpui={gpui}',
                    *(f'-Ldependency={p}' for p in sorted(paths))], cwd=work, check=True)
    data = ''.join((TABS / s / 'gpui/contacts.txt').read_text() for s in INPUT['STUDIES'])
    if data.count('start ') != 216 or data.count('move ') != MOVES:
        raise ValueError('Unexpected contact set')
    result = subprocess.check_output([str(work / 'bench'), *(['--check'] if check else [])],
                                     input=data, text=True)
    if not check:
        grade('local', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    run = parser.add_mutually_exclusive_group()
    run.add_argument('--check', type=Path, metavar='PROFILE')
    run.add_argument('--time', type=Path, metavar='PROFILE')
    args = parser.parse_args()
    if args.check or args.time:
        with tempfile.TemporaryDirectory() as tmp:
            replay(Path(tmp), (args.check or args.time).resolve(), bool(args.check))
    else:
        for trial in ('first', 'repeat'):
            grade(trial, (HERE / f'{trial}.csv').read_text())
