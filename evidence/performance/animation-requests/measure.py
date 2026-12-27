"""Compare pinned GPUI 0.2.2 with and without the adjacent-request patch.

Run python3 evidence/performance/animation-requests/measure.py after preparing
GPUI and fetching Cargo dependencies. Changes and builds use a temporary copy.
The harness uses GPUI's queue storage, enqueue methods and dispatch loop with
a u64 view ID and a recording App. It counts alloc/realloc calls while
enqueueing, including storage growth but excluding dispatch and the log.

Each batch has N requests from one view, N explicit callbacks, or N groups
of two requests then an explicit callback. The one-slot alternative varies
only the inline capacity. The receipt used debug mode on arm64 macOS.
No rendered frames, timings or power use are measured.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PATCH = ROOT / 'patches/gpui-0.2.2-animation-requests.patch'


def harness(folder):
    packages = tomllib.loads((ROOT / 'Cargo.lock').read_text())['package']
    smallvec, = [p for p in packages if p['name'] == 'smallvec']
    (folder / 'Cargo.toml').write_text(f"""
[package]
name = "animation-queue"
version = "0.0.0"
edition = "2024"
[workspace]
[features]
revised = ["dep:smallvec"]
[dependencies]
smallvec = {{version = "={smallvec['version']}", features = ["union"], optional = true}}
[[bin]]
name = "animation-queue"
path = "queue.rs"
""")
    subprocess.run(['cargo', 'generate-lockfile', '--offline', '-q'], cwd=folder, check=True)
    if smallvec not in tomllib.loads((folder / 'Cargo.lock').read_text())['package']:
        raise RuntimeError('smallvec dependency does not match the root lock')
    return smallvec['version']


def run(folder, revised, one=False):
    source = (folder / 'src/window.rs').read_text()

    def between(start, end):
        a = source.index(start)
        return source[a:source.index(end, a)]

    kind = source.split('pub struct DismissEvent;', 1)[1].split('pub(crate) type AnyMouseListener', 1)[0]
    methods = between('pub fn on_next_frame(', '/// Spawn the future returned')
    dispatch = between('for callback in next_frame_callbacks {', '\n                        })')
    storage = between('let next_frame_callbacks: ', ' = Default::default();').split(': ')[1]
    if f'    next_frame_callbacks: {storage},' not in source:
        raise RuntimeError('Queue storage and initializer differ')
    if one:
        storage = storage.replace('[FrameCallback; 4]', '[FrameCallback; 1]')
    (folder / 'methods.rs').write_text(f"""
#[cfg(feature = "revised")]
use smallvec::SmallVec;
type Queue = {storage};
{kind}
impl Window {{
    {methods}
}}
fn dispatch(window: &mut Window, cx: &mut App) {{
    let next_frame_callbacks = window.next_frame_callbacks.take();
    {dispatch}
}}
""")
    flags = ['--features', 'revised'] if revised else []
    target = str(folder / 'target')
    env = dict(os.environ, CARGO_TARGET_DIR=target, CARGO_BUILD_BUILD_DIR=target, CARGO_INCREMENTAL='0')
    output = subprocess.check_output(['cargo', 'run', '--offline', '--locked', '-q', *flags],
                                     env=env, cwd=folder, text=True)
    lines = output.splitlines()
    _, item, queue = lines.pop(0).split()
    result = dict(slotBytes=int(item), queueBytes=int(queue), viewNotifications=[],
                  viewAllocations=[], explicitAllocations=[], mixedAllocations=[])
    for line in lines:
        case, _, deliveries, allocs = line.split()
        if case == 'view':
            result['viewNotifications'].append(int(deliveries))
        result[case + 'Allocations'].append(int(allocs))
    return result


def compare(gpui):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / 'src').mkdir()
        shutil.copy(gpui / 'src/window.rs', folder / 'src')
        shutil.copy(HERE / 'queue.rs', folder)
        subprocess.run(['git', 'init', '-q'], cwd=folder, check=True)
        version = harness(folder)
        apply = ['git', 'apply', '--unidiff-zero']
        if not subprocess.run([*apply, '--reverse', '--check', PATCH],
                              cwd=folder, capture_output=True).returncode:
            subprocess.run([*apply, '--reverse', PATCH], cwd=folder, check=True)
        before = run(folder, False)
        subprocess.run([*apply, PATCH], cwd=folder, check=True)
        one = run(folder, True, one=True)
        after = run(folder, True)
    counts = [1, 2, 3, 4, 8, 32]
    if before['viewNotifications'] != [120 * n for n in counts]:
        raise RuntimeError('Missing baseline')
    if one['queueBytes'] >= after['queueBytes']:
        raise RuntimeError('Expected different inline capacities')
    if after['viewAllocations'] != [0] * len(counts):
        raise RuntimeError('Unexpected allocation for same-view requests')
    for case in ('explicitAllocations', 'mixedAllocations'):
        if any(y > x for x, y in zip(before[case], after[case], strict=True)):
            raise RuntimeError(f'Extra allocations for {case}')
    return dict(smallvec=version, batches=120, counts=counts,
                before=before, inlineOneAlternative=one, after=after)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpui', default=Path('.deps/gpui'), type=Path)
    print(json.dumps(compare(parser.parse_args().gpui), indent=2))
