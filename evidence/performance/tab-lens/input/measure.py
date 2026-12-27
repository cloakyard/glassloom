"""Count the spring and stretch evaluations inside Motion.track on archived input."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TABS = ROOT / 'evidence/interaction/apple-27/tabs'
STUDIES = ('return', 'flick', 'span', 'clearance', 'trajectory')
BEFORE, AFTER = '9840fc919', '88091f5b7'

# Use the production controller with the same clock and numerical types as
# the archived release replay. Count only work inside the movement handler.
HEADER = """
#![allow(unused)]
mod elasticity;
mod spring;
use elasticity::{GlassTabElasticity, Axis, Carry, Response, Sweep};
use gpui::{Bounds, ElementId, Pixels, Point, point, px, size};
use spring::{GlassSpring, GlassSpringSample, SpringRelease};
use std::{time::{Duration, Instant}, sync::atomic::{AtomicBool, AtomicUsize, Ordering::Relaxed}};
static COUNT: AtomicBool = AtomicBool::new(false);
static SPRINGS: AtomicUsize = AtomicUsize::new(0);
static SWEEPS: AtomicUsize = AtomicUsize::new(0);
fn count(metric: &AtomicUsize) {
    if COUNT.load(Relaxed) {
        metric.fetch_add(1, Relaxed);
    }
}
"""
MOVE = """
            "move" => {
                let t = at(values[0]);
                COUNT.store(true, Relaxed);
                motion.track(point(v(1), v(2)), t);
                COUNT.store(false, Relaxed);
                let grip = motion.grip.unwrap();
                println!("POINT {} {} {} {:?} {}",
                    f32::from(grip.center.pixels(t)).to_bits(),
                    f32::from(grip.width.pixels(t)).to_bits(),
                    motion.velocity.to_bits(),
                    motion.sweep.map(|s| s.sample(t).to_bits()),
                    grip.first_move.duration_since(start).as_nanos());
            }
"""


def replace_once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f'Missing or ambiguous source marker {anchor!r}')
    return text.replace(anchor, replacement)


def replay(revision, flags):
    def source(name):
        path = f'{revision}:crates/glassloom/src/{name}.rs'
        return subprocess.check_output(['git', 'show', path], cwd=ROOT, text=True)

    lens = source('navigation/lens')
    start = lens.index('/// Optical size')
    hit = lens.index('// The floating lens', start)
    frame = lens.index('#[derive(Clone, Copy, Debug, PartialEq)]', hit)
    bar = lens.index('pub(super) struct BarLens', frame)
    first = 'let envelope = (-d * t).exp();'
    second = 'let fast = (-t / 0.012).exp();'
    spring = replace_once(source('spring'), first, 'crate::count(&crate::SPRINGS);' + first)
    elasticity = replace_once(source('navigation/elasticity'), second,
                              'crate::count(&crate::SWEEPS);' + second)
    fixture = (TABS / 'trajectory/gpui/replay.rs').read_text()
    fixture = replace_once(fixture, '#[test]\nfn recorded()', 'fn main()')
    fixture = replace_once(fixture, '"move" => motion.track(point(v(1), v(2)), at(values[0])),', MOVE)
    fixture = fixture.rstrip().removesuffix('}') + """
        println!("{} {}", SPRINGS.load(Relaxed), SWEEPS.load(Relaxed));
    }
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / 'spring.rs').write_text(spring)
        (work / 'elasticity.rs').write_text(elasticity)
        (work / 'work.rs').write_text(HEADER + lens[start:hit] + lens[frame:bar] + fixture)
        subprocess.run(['rustc', '--edition=2024', 'work.rs', *flags], cwd=work, check=True)
        results = {}
        for name in STUDIES:
            path = TABS / name / 'gpui/contacts.txt'
            lines = subprocess.check_output([str(work / 'work')], env=dict(CONTACTS=str(path)),
                                            text=True).splitlines()
            springs, sweeps = map(int, lines.pop().split())
            points = sum(line.startswith('POINT ') for line in lines)
            checks = sum(line.startswith('REPLAY ') for line in lines)
            rows = path.read_text().splitlines()
            assert points == sum(row.startswith('move ') for row in rows) > 0
            assert checks == sum(row.startswith('check ') for row in rows) > 0
            results[name] = lines, springs, sweeps, points, checks
    return results


def main(flags):
    left, right = replay(BEFORE, flags), replay(AFTER, flags)
    report = {}
    for name in STUDIES:
        old, springs, sweeps, points, checks = left[name]
        new, after, updated, _, _ = right[name]
        assert old == new, name
        assert after < springs and updated <= sweeps, name
        report[name] = dict(moves=points, checks=checks, springs=[springs, after],
                            sweeps=[sweeps, updated], sha256=sha256('\n'.join(old).encode()).hexdigest())
    print(json.dumps(dict(before=BEFORE, after=AFTER, matched=report), indent=2))


if __name__ == '__main__':
    dependencies = runpy.run_path(str(HERE.parent / 'measure.py'))['dependencies']
    main(dependencies(ROOT / 'Cargo.toml'))
