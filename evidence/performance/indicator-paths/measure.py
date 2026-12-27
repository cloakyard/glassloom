"""Run from a prepared checkout with python3 evidence/performance/indicator-paths/measure.py.

Build both controllers against the same GPUI 0.2.2. Use the actual PathBuilder
and logical paint operations, with a recording host in place of a native window.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BEFORE = '639c8b618'
AFTER = 'cd8f07af0'


def flags(manifest):
    # Resolve dependencies from cargo even with separate build directories.
    paths, lib = set(), None
    args = ['cargo', 'test', '--locked', '-q', '-p', 'glassloom', '--lib', '--no-run',
            '--message-format=json', '--manifest-path', manifest]
    for line in subprocess.check_output(args).splitlines():
        artifact = json.loads(line)
        if artifact['reason'] == 'compiler-artifact':
            for name in artifact['filenames']:
                path = Path(name)
                paths.add(path.parent)
                if artifact['target']['name'] == 'gpui' and path.suffix == '.rlib':
                    lib = path
    if not lib:
        raise RuntimeError('Missing GPUI')
    return ['--extern', f'gpui={lib}', *(f'-Ldependency={path}' for path in sorted(paths))]


def controller(revision):
    def source(name):
        path = f'crates/glassloom/src/{name}.rs'
        return subprocess.check_output(['git', 'show', f'{revision}:{path}'], text=True)

    activity = source('activity')
    spinner = activity[activity.index('fn spoke_alpha'):activity.index('#[cfg(test)]')]
    indicator = source('indicators')
    # Use the exact numeric paint branches, omitting optional bar interpolation.
    body = indicator.split('activity::paint(w,', 1)[1].split(';', 1)[1].split('#[cfg(', 1)[0]
    body = body[:body.index('if !gauge')] + body[body.index('bar(w,'):]
    bar = indicator[indicator.index('#[derive(Clone, Copy, PartialEq)]\nenum Bar'):
                    indicator.index('// Interpolate the actual cap')]
    ring = indicator[indicator.index('fn bar('):indicator.index('mod access {')].rsplit('#[cfg(', 1)[0]
    code = f"""
#![allow(unused_mut,unused_variables)]
use super::*;
mod activity {{
    use super::*;
    {spinner.replace('fn spinner(', 'pub(super) fn spinner(')}
}}
{bar}
{ring}
pub fn draw(w: &mut Window, bounds: Bounds<Pixels>, case: &str, fraction: f32, tick: usize) {{
    let circular = case != "hidden_bar";
    let gauge = case != "progress";
    let bar_style = if gauge {{ Bar::Gauge }} else {{ Bar::Progress }};
    let visible = !bounds.intersect(&w.content_mask().bounds).is_empty();
    let dark = tick >= 60;
    let inactive = tick % 30 >= 20;
    let ink = Hsla::from(rgb(if dark {{ 0xffffff }} else {{ 0 }}));
    let tint = Hsla::from(rgb(if tick < 35 {{ 0x0087fc }} else {{ 0xf04f7a }}));
    if case.starts_with("spinner") {{
        let ms = (tick * 1000 / 120 % 800) as f32 + 75.;
        activity::spinner(w, bounds, ink, ms);
    {body}
}}
"""
    return code.replace('path.build()', '{ BUILDS.fetch_add(1, Relaxed); path.build() }')


def replay(manifest, after):
    args = flags(manifest)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        shutil.copy(HERE / 'work.rs', folder)
        (folder / 'before.rs').write_text(controller(BEFORE))
        (folder / 'after.rs').write_text(controller(after))
        subprocess.run(['rustc', '--edition=2024', 'work.rs', *args], cwd=folder, check=True)
        output = subprocess.check_output([folder / 'work'], text=True)
    cases = {}
    for line in output.splitlines():
        name, *values = line.split()
        cases[name] = list(map(int, values))
    for name in ('spinner', 'gauge', 'progress', 'occlusion'):
        built, reused, old, new, matches, *_ = cases[name]
        if not (0 < reused < built and new < old and matches):
            raise ValueError(f'{name}: missing path savings or visible paints')
    for name in ('spinner_scroll', 'gauge_scroll', 'changing'):
        built, reused, old, new, matches, *_ = cases[name]
        if not (built == reused and matches and new <= old + 1):
            raise ValueError(f'{name}: unexpected rebuild or allocation beyond state setup')
    for name in ('hidden_bar', 'hidden_ring'):
        _, reused, _, new, matches, culled, retained = cases[name]
        if not culled or reused or new or matches or retained:
            raise ValueError(f'{name}: fully clipped paints or retained geometry')
    return cases


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest-path', type=Path, default=Path('Cargo.toml'))
    parser.add_argument('--after', default=AFTER)
    args = parser.parse_args()
    print(json.dumps(dict(
        revisions=[BEFORE, args.after], ticks=120,
        scope='GPUI 0.2.2 on arm64 macOS, no window, GPU or timing measurement.',
        inputs='32 pt spinner and 58 pt half gauge from the indicators scene. '
               'Known progress steps through 0, 25, 73 and 100 percent. '
               'Motion cases move 0.25 pt per tick or continuously change the value. '
               'Occlusion clips the gauge completely for 30 ticks and partly for 30.',
        comparison='Logical path Debug representations, ink, and ordered quad properties. '
                   'A recording host stands in for element state and paint. '
                   'Numeric bars omit optional interpolation. Accessibility is outside this replay.',
        allocations='alloc and realloc calls during draw, including the state slot. '
                    'Excludes the window state map, paint log storage and rendering. '
                    'Retained bytes are requested storage freed on dropping the final state.',
        columns=['buildsBefore', 'buildsAfter', 'allocationsBefore', 'allocationsAfter',
                 'matchedPaints', 'culledPaints', 'stateBytesAtEnd'],
        cases=replay(args.manifest_path, args.after)),
        indent=2))
