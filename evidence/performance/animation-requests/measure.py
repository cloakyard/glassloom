"""Compare pinned GPUI 0.2.2 with and without the adjacent-request patch.

Run python3 evidence/performance/animation-requests/measure.py in a prepared checkout.
Only a temporary copy of src/window.rs is changed. The Rust harness compiles
the actual queue methods and dispatch loop with a u64 view ID and a recording
App. Each batch represents one view with the indicated number of requests.
Count alloc/realloc calls while enqueueing, including Vec growth, excluding
dispatch and the log. The receipt used rustc in debug mode on arm64 macOS.
No rendered frames, timings or power use are measured.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCH = HERE.parents[2] / 'patches/gpui-0.2.2-animation-requests.patch'


def run(folder, revised):
    source = (folder / 'src/window.rs').read_text()

    def between(start, end):
        a = source.index(start)
        return source[a:source.index(end, a)]

    kind = source.split('pub struct DismissEvent;', 1)[1].split('pub(crate) type AnyMouseListener', 1)[0]
    methods = between('pub fn on_next_frame(', '/// Spawn the future returned')
    dispatch = between('for callback in next_frame_callbacks {', '\n                        })')
    (folder / 'methods.rs').write_text(f"""
{kind}
impl Window {{
    {methods}
}}
fn dispatch(window: &mut Window, cx: &mut App) {{
    let next_frame_callbacks = window.next_frame_callbacks.take();
    {dispatch}
}}
""")
    flags = ['--cfg', 'revised'] if revised else []
    subprocess.run(['rustc', '--edition=2024', *flags, 'queue.rs'], cwd=folder, check=True)
    rows = subprocess.check_output([folder / 'queue'], text=True)
    return [list(map(int, line.split())) for line in rows.splitlines()]


def compare(gpui):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / 'src').mkdir()
        shutil.copy(gpui / 'src/window.rs', folder / 'src')
        shutil.copy(HERE / 'queue.rs', folder)
        subprocess.run(['git', 'init', '-q'], cwd=folder, check=True)
        apply = ['git', 'apply', '--unidiff-zero']
        if not subprocess.run([*apply, '--reverse', '--check', PATCH],
                              cwd=folder, capture_output=True).returncode:
            subprocess.run([*apply, '--reverse', PATCH], cwd=folder, check=True)
        before = run(folder, False)
        subprocess.run([*apply, PATCH], cwd=folder, check=True)
        after = run(folder, True)
    if not before or [r[0] for r in before] != [r[0] for r in after]:
        raise RuntimeError('Missing comparison')
    if any(y[2] >= x[2] for x, y in zip(before, after)):
        raise RuntimeError('Expected fewer allocations for every case')
    return dict(batches=120, columns=['requestsPerBatch', 'notifications', 'enqueueAllocations'],
                before=before, after=after)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpui', default=Path('.deps/gpui'), type=Path)
    print(json.dumps(compare(parser.parse_args().gpui), indent=2))
