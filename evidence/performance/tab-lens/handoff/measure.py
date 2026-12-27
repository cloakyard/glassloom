"""Count work during touch release only, comparing the two Rust controllers."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
INPUT = runpy.run_path(str(HERE.parent / 'input/measure.py'))
ROOT, TABS = INPUT['ROOT'], INPUT['TABS']
BEFORE, AFTER = 'be50a4695', '738bd8dc2'
replace = INPUT['replace_once']

# Sample outside the counter. Preserve the production replay's order and
# never insert an extra frame, even when no paint preceded the release.
OBSERVE = """
fn observe(s: &Motion, t: Instant, style: GlassTabLens) {
    let f = s.last.unwrap();
    let state = [s.press, s.shoulder, s.backing].map(|axis| axis.map(|p| {
        let at = p.sample(t, style.duration);
        (at.value.to_bits(), at.velocity.to_bits())
    }));
    let rect = |r: Rect| [r.left(), r.top(), r.size.width, r.size.height]
        .map(|v| f32::from(v).to_bits());
    let ink = [f.lift, f.width_lift, f.strain, f.flatten, f.lean, f.stretch,
               f32::from(f.coast)].map(f32::to_bits);
    println!("STATE {:?} {:?} {:?} {:?} {:?} {} {}",
        state, rect(f.rect), rect(f.optical_bounds(style)), rect(s.plate(s.boxes[0], t)),
        ink, s.current, s.velocity.to_bits());
}
"""


def replay(rev, flags):
    def source(module):
        return subprocess.check_output(
            ['git', 'show', f'{rev}:crates/glassloom/src/{module}.rs'], cwd=ROOT, text=True)

    lens = source('navigation/lens')
    start = lens.index('/// Optical size')
    hit = lens.index('// The floating lens', start)
    frame = lens.index('#[derive(Clone, Copy, Debug, PartialEq)]', hit)
    bar = lens.index('pub(super) struct BarLens', frame)
    controller = lens[start:hit] + lens[frame:bar]
    # Each rising pressure read is a subset of the total spring calls.
    header = INPUT['HEADER'].replace('SWEEPS', 'RISES')
    rise = 'GlassSpring::new(period.mul_f64(0.65), 0.25)'
    controller = replace(controller, rise, 'count(&RISES);' + rise)
    envelope = 'let envelope = (-d * t).exp();'
    spring = replace(source('spring'), envelope, 'crate::count(&crate::SPRINGS);' + envelope)
    fixture = (TABS / 'trajectory/gpui/replay.rs').read_text()
    fixture = replace(fixture, '#[test]\nfn recorded()', 'fn main()')
    fixture = replace(fixture, 'let j = motion.finish', 'COUNT.store(true, Relaxed); let j = motion.finish')
    fixture = replace(fixture, 'motion.sync(', '''
                COUNT.store(false, Relaxed);
                observe(&motion, t, style);
                motion.sync(''')
    fixture = replace(fixture, 'let b = f.optical_bounds(style);',
                      'observe(&motion, at(values[0]), style); let b = f.optical_bounds(style);')
    fixture = fixture.rstrip().removesuffix('}') + """
        println!("{} {}", SPRINGS.load(Relaxed), RISES.load(Relaxed));
    }
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / 'spring.rs').write_text(spring)
        (work / 'elasticity.rs').write_text(source('navigation/elasticity'))
        (work / 'run.rs').write_text(header + controller + OBSERVE + fixture)
        subprocess.run(['rustc', '--edition=2024', 'run.rs', *flags], cwd=work, check=True)
        for name in INPUT['STUDIES']:
            path = TABS / name / 'gpui/contacts.txt'
            rows = path.read_text().splitlines()
            ups = sum(r.startswith('up ') for r in rows)
            checks = sum(r.startswith('check ') for r in rows)
            lines = subprocess.check_output([str(work / 'run')], env=dict(CONTACTS=str(path)),
                                            text=True).splitlines()
            springs, rises = map(int, lines.pop().split())
            if not ups or not checks or sum(r.startswith('STATE ') for r in lines) != ups + checks:
                raise ValueError(f'Missing handoff or landing states for {name}')
            yield name, (ups, checks, lines, springs, rises)


def main(flags):
    before, after = (dict(replay(rev, flags)) for rev in (BEFORE, AFTER))
    result = {}
    for name, (ups, checks, lines, springs, rises) in before.items():
        new_ups, new_checks, new_lines, fewer, shared = after[name]
        if (ups, checks, lines) != (new_ups, new_checks, new_lines):
            raise ValueError(f'Changed state or geometry in {name}')
        if not (fewer < springs and shared == ups and rises - shared == springs - fewer):
            raise ValueError(f'Unexpected spring count for {name}')
        result[name] = dict(releases=ups, checks=checks, springs=[springs, fewer],
                            press_samples=[rises, shared], sha256=sha256('\n'.join(lines).encode()).hexdigest())
    print(json.dumps(dict(before=BEFORE, after=AFTER, matched=result), indent=2))


if __name__ == '__main__':
    dependencies = runpy.run_path(str(HERE.parent / 'measure.py'))['dependencies']
    main(dependencies(ROOT / 'Cargo.toml'))
