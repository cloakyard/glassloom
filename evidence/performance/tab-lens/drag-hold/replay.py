"""Replay pauses, drift and reversals on both GPUI tab layouts."""

import argparse
import json
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
replay = runpy.run_path(str(HERE.parents[1] / "drag_replay.py"))
replace = replay["replace"]
BASE = "df62a9085"
REVISED = "6b2ec1168"
SCENES = ("native/views", "native/tabs")
CASES = ("touch-rim-release", "touch-rim-reverse", "touch-rim-cancel", "touch-rim-cross")


def instrument(files, scenes):
    path = "crates/glassloom/src/navigation/lens.rs"
    track = "fn track(&mut self, at: Position, now: Instant) {"
    source = replace(files[path].decode(), track, track + ' eprintln!("drag.update");')
    files[path] = source.replace(
        "cx.notify();", 'eprintln!("drag.notify"); cx.notify();'
    ).encode()

    # Scope the inspector's ReduceMotion action to this tab view via the
    # public API. The host system setting in the report remains untouched.
    anchor = 'let mut group = GlassTabSection::new("Journal");'
    scenes = replace(scenes, anchor, """
        if self.timeline.reduced {
            tabs = tabs.tab_lens(glassloom::GlassTabLens {
                duration: std::time::Duration::ZERO, ..Default::default()
            });
        }
    """ + anchor)
    marker = 'let start = if name == "touch-rim-release" { y } else { rim };'
    scenes = replace(scenes, marker, """
        const fn pause(x: u16, y: u16) -> [Input; 242] {
            const fn contact(x: u16, y: u16) -> Input {
                sample(1, Move, x, y, &["drag-moved"])
            }
            let mut inputs = [contact(x, y); 242];
            let mut i = 0;
            while i < 120 {
                inputs[i] = contact(x, y + 1 - (i % 2) as u16);
                inputs[120+i] = contact(x + 3 - (i % 4) as u16, y);
                i += 1;
            }
            // Visit Map, then restore the original lift point over Notes.
            inputs[240] = contact(180, y);
            inputs
        }
        let inputs: &'static [_] = match (scene, name) {
            ("native/views", "touch-rim-cross") => &const { pause(296, 178) },
            ("native/views", _) => &const { pause(296, 163) },
            (_, "touch-rim-cross") => &const { pause(251, FLAT_ROW) },
            _ => &const { pause(251, FLAT_EDGE) },
        };
    """ + marker)
    after_preview = "let (x, phase, action, value, changes):"
    return replace(scenes, after_preview, """
        if name == "touch-rim-cross" {
            steps.push(tab("reduce", ReduceMotion, 0, 0));
        }
        steps.push(tab("pause", Burst(inputs), 0, 0));
    """ + after_preview)


def kinds(case):
    return ["vertical"] * 120 + ["horizontal"] * 120 + ["cross"] * 2


def measure():
    return {
        scene: replay["measure"](
            scene, CASES, (BASE, REVISED), ("navigation/lens",), instrument, kinds
        )
        for scene in SCENES
    }


def validate(record):
    for scene in SCENES:
        revisions = record[scene]["revisions"]
        for case in CASES:
            previous = revisions[BASE][case]
            current = revisions[REVISED][case]
            assert current["settings"]["renderer"] == "metal"
            assert current["settings"]["nativeWindow"] == "hidden"
            assert len(bytes.fromhex(current["rgba"])) == 32
            assert current["checks"] > 0
            for field in ["checkpoints", "rgba", "checks", "settings"]:
                assert current[field] == previous[field], (scene, case, field)
            stages = ["initial", "press", "hold", "cross", "preview"]
            reduced = case.endswith("cross")
            if reduced:
                stages.append("reduce")
            stages.append("pause")
            if case.endswith("reverse"):
                stages.extend(["reverse", "return"])
            commit = case.endswith(("release", "cross"))
            expected = [[stage, 0, 0] for stage in stages]
            expected.extend(
                [stage, 2 if commit else 0, int(commit)]
                for stage in ["release", "landing", "final"]
            )
            assert current["checkpoints"] == expected
            for kind in set(kinds(case)):
                count = kinds(case).count(kind)
                # A duration change must refresh the targets on the first
                # move even though its x coordinate stayed the same.
                updates = int(reduced) if kind == "vertical" else count
                notify = 0 if kind == "horizontal" and reduced else updates
                assert previous["work"][kind] == {
                    "events": count, "update": count, "notify": count
                }
                assert current["work"][kind] == {
                    "events": count, "update": updates, "notify": notify
                }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="regrade saved report offline")
    if parser.parse_args().check:
        results = json.loads((HERE / "results.json").read_bytes())
    else:
        results = measure()
    validate(results)
    print(json.dumps(results, indent=2))
