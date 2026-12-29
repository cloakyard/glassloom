"""Replay a shared toolbar frame at several layout-to-paint offsets."""
import csv
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
idle = runpy.run_path(str(HERE.parent / 'measure.py'))
study, source, part = idle['STUDY'], idle['source'], idle['part']
BEFORE, AFTER = 'cd3e74fb3', 'daa0cc38e'


def current(name):
    return source(AFTER, name)


def replace(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def extract(work):
    # Reuse the original controller inputs, stream parser and timing loop.
    idle['extract'](work)
    assert source(BEFORE, 'spring') == current('spring') == (work / 'spring.rs').read_text()
    assert source(BEFORE, 'button') == current('button')
    assert source(BEFORE, 'toolbar_highlight') == source(idle['AFTER'], 'toolbar_highlight')
    old = (work / 'after.rs').read_text().split('#[cfg(test)]')[0]
    (work / 'before.rs').write_text(old + '''
    fn face(f: &Feedback, hovered: bool, clock: impl Fn() -> Instant) -> f32 {
        f.opacity(hovered, clock)
    }
    ''')
    s = current('toolbar_highlight')
    code = part(s, '#[derive(Clone, Copy, PartialEq)]', '    pub(crate) fn paint')
    code += '}\n' + part(s, '#[derive(Clone, Copy)]\nstruct Lift', '#[cfg(test)]')
    tests = s[s.index('#[cfg(test)]'):]
    code += replace(tests, part(tests, '    #[test]\n    fn skipping_a_whole_touch',
                               '    #[test]\n    fn preview_notifications'), '')
    (work / 'after.rs').write_text(code + '''
    fn face(f: &Feedback, hovered: bool, _: impl Fn() -> Instant) -> f32 {
        f.opacity(hovered)
    }
    ''')
    runner = work / 'run.rs'
    code = replace(runner.read_text(), 'f.opacity(hovered, clock)', 'face(f, hovered, clock)')
    code = replace(code, 'assert_eq!(old.get(), 2 * frames);',
                   'assert_eq!((old.get(), new.get()), (2972, 1489));')
    code = replace(code, 'if case == "released" {', '''
                if case == "hold" {
                    tracking = down;
                    f.track(down, then);
                } else if case == "outside" {
                    tracking = down.moved(true, false);
                    f.track(down, then);
                    f.track(tracking, Instant::now());
                } else if case == "return" {
                    f.track(down, then);
                    f.track(Tracking::Idle, Instant::now());
                } else if case == "released" {''')
    code = replace(code, 'let moving = case == "press";',
                   'let moving = matches!(case, "press" | "outside" | "return");')
    code = replace(code, '"released", "press"]', '"released", "press", "hold", "outside", "return"]')
    # A separate untimed pass supplies a second timestamp only at paint.
    runner.write_text(code)
    (work / 'delay.rs').write_text(code.split('fn main() {')[0] + (HERE / 'delay.rs').read_text())


def main():
    paths = sorted((study['INPUT'] / 'library-toolbar-motion').rglob('swiftui/timeline.json'))
    events, frames, actions = study['stream']('toolbar', paths)
    assert (len(paths), frames, actions) == (6, 2674, 54)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        extract(work)
        for flags in [['--test'], ['-O']]:
            subprocess.run(['rustc', '--edition=2024', *flags, 'run.rs', '-o', 'replay'],
                           cwd=work, check=True)
            if '--test' in flags:
                subprocess.run([work / 'replay', 'after::tests'], cwd=work, check=True)
        rows = subprocess.check_output([work / 'replay'], input=events, text=True).splitlines()
        subprocess.run(['rustc', '--edition=2024', '-O', 'delay.rs', '-o', 'delay'],
                       cwd=work, check=True)
        offsets = subprocess.check_output([work / 'delay'], input=events, text=True)
    print(offsets, end='')
    print(rows[0])
    if len(sys.argv) == 2:
        Path(sys.argv[1]).with_suffix('.delays.csv').write_text(offsets)
        Path(sys.argv[1]).write_text('\n'.join(rows[1:]) + '\n')
    groups = {}
    for case, _, old, new in csv.reader(rows[2:]):
        groups.setdefault(case, []).append((int(old) / 65536, int(new) / 65536))
    for case, pairs in groups.items():
        old, new = zip(*pairs)
        print(case, *(round(median(xs), 2) for xs in (old, new)),
              round(median(a / b for a, b in pairs), 2), sum(a > b for a, b in pairs))


if __name__ == '__main__':
    main()
