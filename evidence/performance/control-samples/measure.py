"""Compare Rust control state on archived SwiftUI clocks without opening a window."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INPUT = ROOT / 'evidence/interaction'
BEFORE, AFTER = 'fa1f02b1b', 'c9ef8b6e3'
SLIDERS = ['slider-catch', 'slider-pacing', 'slider-return', 'slider-stepped', 'slider-strokes']


def source(revision, name):
    return subprocess.check_output(['git', 'show', f'{revision}:crates/glassloom/src/{name}.rs'],
                                   cwd=ROOT, text=True)


def part(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def build(revision, work):
    # Retain the complete event and sample math. Stop at paint or host wiring.
    s = source(revision, 'slider')
    slider = (part(s, '#[derive(Clone, Copy, Default)]', '    /// Logical bounding') + '}\n'
              + part(s, 'impl GlassSliderThumb {', '    /// Paint after the track')
              + part(s, '    /// Sample the current animation', '#[cfg(test)]'))
    blend = 'let blend = fade + u * v * v;'
    if slider.count(blend) != 1:
        raise ValueError('Expected exactly one slider width blend')
    slider = slider.replace(blend, 'BLENDS.fetch_add(1, Relaxed);' + blend)
    s = source(revision, 'switch')
    switch = (part(s, '#[derive(Clone, Copy)]', '#[derive(Default, Clone, Copy, PartialEq)]')
              + part(s, '/// The response used when', '#[derive(Clone, Copy)]\nstruct SwitchStyle'))
    s = source(revision, 'toolbar_highlight')
    tracking = part(source(revision, 'button'), '#[derive(Clone, Copy, Debug, PartialEq, Default)]\n'
                    'pub(super) enum Tracking', '/// The preview owns the activation')
    toolbar = (tracking + part(s, '#[derive(Clone, Copy, PartialEq)]', '    pub(crate) fn paint')
               + 'fn opacity_at(&self, now: Instant, hovered: bool) -> f32 {'
               + part(s, 'let mut tint = self.tint.get();', 'if opacity != 0.') + 'opacity }}\n'
               + part(s, '#[derive(Clone, Copy)]\nstruct Lift', '#[cfg(test)]'))
    for name, code in [('slider', slider), ('switch', switch), ('toolbar', toolbar)]:
        (work / f'{name}.rs').write_text(code.replace('.saturating_duration_since(', '.counted_age('))
    (work / 'spring.rs').write_text(source(revision, 'spring'))
    shutil.copy(HERE / 'replay.rs', work)
    subprocess.run(['rustc', '--edition=2024', 'replay.rs', '-o', revision], cwd=work, check=True)


def commands(family, data):
    if family == 'toolbar':
        steps = json.loads((ROOT / 'reference/interaction/toolbar-motion.json').read_text())
        for step, cmd in zip(steps, data['commands'], strict=True):
            if step['phase'] != cmd['phase']:
                raise ValueError(cmd)
            yield cmd['ms'], step['event'], int(step['y'] == 0)
        return
    for row in data['events']:
        name = row['name'].split('-')[0]
        if name in ('rest', 'off'):
            continue
        if family == 'slider':
            kind = {'lift': 'press', 'relift': 'press', 'press': 'press', 'catch': 'press',
                    'drop': 'release', 'release': 'release', 'drag': 'move', 'out': 'move',
                    'back': 'move', 'return': 'move', 'fast': 'move', 'slow': 'move'}[name]
            for i, t in enumerate(row['times'], 1):
                yield t, kind, row['from'] + (row['to'] - row['from']) * i / len(row['times'])
        elif 'turn' in row:
            # In the paired fixture "left" and "right" name the starting side.
            side = {'left': 0, 'right': 1}[name]
            yield row['ms'], 'move', 1 - side
            yield row['turn'], 'move', side
        elif name in ('lift', 'again'):
            yield row['ms'], 'press', 0
        # "commit" is the final up in the paired fixture, but a drag
        # preceding "released" in the travel fixture.
        elif name in ('cancel', 'released') or (name == 'commit' and row is data['events'][-1]):
            yield row['ms'], 'release', row['value']
        else:
            yield row['ms'], 'move', {'out': 1, 'turn': 1, 'across': 1, 'commit': 1,
                                      'back': 0, 'return': 0}[name]


def stream(family, paths):
    lines, samples, actions = [], 0, 0
    for path in paths:
        data = json.loads(path.read_text())
        if data['reduceMotion'] or not data.get('key', True):
            raise ValueError(path)
        dark = data['appearance'] == 'dark' if family == 'toolbar' else data['dark']
        lines.append(f'{family} {"dark" if dark else "light"}')
        entries = list(commands(family, data))
        actions += len(entries)
        samples += len(data['frames_ms'])
        entries.extend((t, 'frame', 0) for t in data['frames_ms'])
        # Stable sort keeps input ahead of sampling at an equal timestamp.
        entries.sort(key=lambda e: e[0])
        t0 = entries[0][0]
        lines.extend(f'{round((t-t0)*1e6)} {action} {x}' for t, action, x in entries)
        lines.append('end')
    return '\n'.join(lines) + '\n', samples, actions


def compare(work, family, paths):
    events, frames, actions = stream(family, paths)
    clocks, blends = [], []
    samples = []
    for rev in [BEFORE, AFTER]:
        lines = subprocess.check_output([work / rev], input=events, text=True).splitlines()
        counts = [line.split() for line in lines if line.startswith('counts ')]
        if len(counts) != len(paths) or len(lines) != frames + len(paths):
            raise ValueError(f'Incomplete replay of {family}')
        samples.append([row for row in lines if not row.startswith('counts ')])
        clocks.append(sum(int(row[1]) for row in counts))
        blends.append(sum(int(row[2]) for row in counts))
    if samples[0] != samples[1] or clocks[0] <= clocks[1] or (family == 'slider' and blends[0] <= blends[1]):
        raise ValueError(f'State mismatch or missing savings for {family}')
    result = dict(windows=len(paths), events=actions, samples=frames, elapsed=clocks,
                  sha256=sha256('\n'.join(samples[0]).encode()).hexdigest())
    if family == 'slider':
        result['width_blends'] = blends
    return result


def main():
    folders = {'switch': ['switch/braking'], 'toolbar': ['library-toolbar-motion'],
               'slider': [f'apple-27/{name}' for name in SLIDERS]}
    report = dict(before=BEFORE, after=AFTER)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for rev in [BEFORE, AFTER]:
            build(rev, work)
        for family, roots in folders.items():
            paths = sorted(path for folder in roots for path in (INPUT / folder).rglob('swiftui/timeline.json'))
            if len(paths) != (60 if family == 'slider' else 6):
                raise ValueError(f'Unexpected {family} input set')
            report[family] = compare(work, family, paths)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
