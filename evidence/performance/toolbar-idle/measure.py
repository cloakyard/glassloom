"""Compare the toolbar feedback sampled at archived and live clock times."""
import csv
from pathlib import Path
import runpy
import shutil
import statistics
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
STUDY = runpy.run_path(str(HERE.parent / 'control-samples/measure.py'))
BEFORE, AFTER = '8d94af312', 'a3fad6aa2'
part, source = STUDY['part'], STUDY['source']


def extract(work):
    tracking = part(source(BEFORE, 'button'),
                    '#[derive(Clone, Copy, Debug, PartialEq, Default)]\npub(super) enum Tracking',
                    '    fn mouse_move(') + '}'
    assert tracking[:-1] in source(AFTER, 'button')
    (work / 'tracking.rs').write_text('mod input { use super::*;\n' + tracking + '\n} use input::Tracking;')
    spring = source(BEFORE, 'spring')
    assert spring == source(AFTER, 'spring')
    (work / 'spring.rs').write_text(spring)
    for name, rev in [('before', BEFORE), ('after', AFTER)]:
        s = source(rev, 'toolbar_highlight')
        code = part(s, '#[derive(Clone, Copy, PartialEq)]', '    pub(crate) fn paint')
        if name == 'before':
            # The old layout took one timestamp unconditionally in button.rs.
            code += '''
    fn layout(&mut self, tracking: Tracking, touch: Option<Instant>, dark: bool,
              reduced: bool, clock: impl FnOnce()->Instant) -> Frame {
        self.frame(tracking, touch, dark, reduced, clock())
    }
    fn opacity(&self, hovered: bool, clock: impl FnOnce()->Instant) -> f32 {
        let now = clock();
''' + part(s, 'let mut tint = self.tint.get();', 'if opacity != 0.') + 'opacity }\n'
        code += '}\n' + part(s, '#[derive(Clone, Copy)]\nstruct Lift', '#[cfg(test)]')
        if name == 'after':
            # PairLift needs GPUI geometry. Keep the other controller unit tests.
            tests = s[s.index('#[cfg(test)]'):]
            code += tests.replace(part(tests, '    #[test]\n    fn skipping_a_whole_touch',
                                       '    #[test]\n    fn preview_notifications'), '')
        (work / f'{name}.rs').write_text(code)
    shutil.copy(HERE / 'run.rs', work)


def main():
    paths = sorted((STUDY['INPUT'] / 'library-toolbar-motion').rglob('swiftui/timeline.json'))
    events, frames, actions = STUDY['stream']('toolbar', paths)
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
    print(rows[0])
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text('\n'.join(rows[1:]) + '\n')
    groups = {}
    for case, _, old, new in csv.reader(rows[2:]):
        groups.setdefault(case, []).append((int(old) / 65536, int(new) / 65536))
    for case, pairs in groups.items():
        old, new = zip(*pairs)
        print(case, *(round(statistics.median(xs), 2) for xs in (old, new)),
              round(statistics.median(a / b for a, b in pairs), 2), sum(a > b for a, b in pairs))


if __name__ == '__main__':
    main()
