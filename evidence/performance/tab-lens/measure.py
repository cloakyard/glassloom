"""Run from a prepared checkout with python3 evidence/performance/tab-lens/measure.py.

The application is not launched. Compare the actual controller and request
expressions at two revisions on a fixed clock, using the same GPUI dependency.
Only the synchronization of already allocated integer keys is profiled.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BEFORE = 'f4aaa235f'
AFTER = '615df9486'


def dependencies(manifest):
    # Cargo supports separate build and target directories.
    command = ['cargo', 'test', '--locked', '-q', '-p', 'glassloom', '--lib',
               '--no-run', '--message-format=json', '--manifest-path', manifest]
    paths = set()
    gpui = None
    for line in subprocess.check_output(command).splitlines():
        message = json.loads(line)
        if message['reason'] == 'compiler-artifact':
            for name in message['filenames']:
                path = Path(name)
                paths.add(path.parent)
                if message['target']['name'] == 'gpui' and path.suffix == '.rlib':
                    gpui = path
    if gpui is None:
        raise RuntimeError('Missing GPUI library')
    return ['--extern', f'gpui={gpui}', *(f'-Ldependency={p}' for p in sorted(paths))]


def run(revision, flags):
    def source(name):
        path = f'{revision}:crates/glassloom/src/{name}.rs'
        return subprocess.check_output(['git', 'show', path], text=True)

    # Retain Motion, the spring, and the exact key sync, drawing and next-frame
    # conditions. Replace only the wall clock. Skip rendering and event wiring.
    lens = source('navigation/lens')
    imports = next(s for s in lens.splitlines() if s.startswith('use super::elasticity'))
    start = lens.index('/// Optical size')
    hit = lens.index('// The floating lens', start)
    frame = lens.index('#[derive(Clone, Copy, Debug, PartialEq)]', hit)
    bar = lens.index('pub(super) struct BarLens', frame)
    a = lens.index('s.sync(', bar)
    sync = lens[a:lens.index(';', a)].replace('Instant::now()', 'now')
    a = lens.index('s.grip.is_some()', a)
    moving = lens[a:lens.index('\n', a)].replace('Instant::now()', 'now')
    b = lens.index('if frame.stretch', bar)
    request = lens[b+3:lens.index('{', b)]
    helpers = f"""
fn sync(s:&mut Motion, keys:&[usize], current:usize, now:Instant){{{sync};}}
fn active(s:&Motion,now:Instant)->bool{{{moving}}}
fn request(s:&Motion,frame:Frame,now:Instant,style:GlassTabLens,moving:bool)->bool{{{request}}}
"""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        shutil.copy(HERE / 'work.rs', folder)
        (folder / 'spring.rs').write_text(source('spring'))
        (folder / 'elasticity.rs').write_text(source('navigation/elasticity'))
        controller = imports.replace('super::', '') + '\n' + lens[start:hit] + lens[frame:bar]
        (folder / 'controller.rs').write_text(controller + helpers)
        subprocess.run(['rustc', '--edition=2024', 'work.rs', *flags], cwd=folder, check=True)
        out = subprocess.check_output([str(folder / 'work')], text=True)
    samples, calls, counts = [], {}, {}
    for line in out.splitlines():
        kind, case, *values = line.split()
        if kind == 'sample':
            samples.append(line)
        elif kind == 'alloc':
            calls[case] = int(values[0])
        elif kind == 'work':
            rate, requests, draws = values
            if requests != draws and case != 'hold':
                raise ValueError(f'Unexpected handoff in {line}')
            counts.setdefault(rate, {})[case] = int(requests)
        else:
            raise ValueError(line)
    return samples, calls, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest-path', default='Cargo.toml')
    parser.add_argument('--after', default=AFTER)
    args = parser.parse_args()
    flags = dependencies(args.manifest_path)
    left, alloc_before, before = run(BEFORE, flags)
    right, alloc_after, after = run(args.after, flags)
    if left != right or not left:
        raise ValueError('Tab slot, optical bounds, backing or pressure samples differ')
    if any(alloc_after.values()):
        raise ValueError('Unexpected allocations while reusing the five-key buffer')
    for rate in before:
        for case in ('idle', 'hold', 'sweep', 'reversal', 'cancel', 'reduced', 'switch'):
            if before[rate][case] != after[rate][case]:
                raise ValueError(f'Unexpected change in {case} on {rate} Hz clock')
        for case in ('release', 'tap', 'retap', 'mouse'):
            if before[rate][case] <= after[rate][case]:
                raise ValueError(f'No savings in {case} on {rate} Hz clock')
    print(json.dumps(dict(
        revisions=[BEFORE, args.after],
        scope='Analytical Rust controller. No GPU, displayed frames or wall timing.',
        keys='240 five-key syncs per case after setup. Reorder rotates the IDs on each sync.',
        allocation_calls=[alloc_before, alloc_after],
        clock='2 s from lift, except idle and hold from start. Count requests until sleep or new input.',
        inputs='94 by 36 pt tabs. Tap and switch press 40 ms, release and change press 1 s. '
               'Switch and change target a different tab. Mouse selects the current tab after 1 s.',
        limits='The earlier return to static labels and fill is not a pixel comparison.',
        geometry='Matched f32 bits of slot, optical rectangle, plate, both lifts, flattening and strain.',
        matched_samples=len(left),
        clocks='Forced and request-driven separately. Compare corresponding clocks across revisions.',
        animation_requests_hz=[before, after],
    ), indent=2))


if __name__ == '__main__':
    main()
