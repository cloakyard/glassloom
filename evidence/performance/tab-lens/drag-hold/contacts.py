"""Compare the GPUI movement handler on archived SwiftUI touch input."""

import json
import runpy
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
inputs = runpy.run_path(str(HERE.parent / "input/measure.py"))
drag = runpy.run_path(str(HERE / "replay.py"))
TABS = inputs["TABS"]
replace = inputs["replace_once"]


def controller(revision, flags):
    def source(name):
        return subprocess.check_output(
            ["git", "show", f"{revision}:crates/glassloom/src/{name}.rs"],
            cwd=inputs["ROOT"], text=True,
        )

    # Compile the numerical controller without a window or any drawing
    # hooks. Use the same release helper as the GPUI unit tests.
    lens = source("navigation/lens")
    first = lens.index("/// Interaction feedback")
    hit = lens.index("// Both devices own the whole tab")
    frame = lens.index("#[derive(Clone, Copy, Debug, PartialEq)]", hit)
    bar = lens.index("pub(super) struct BarLens")
    landing = lens[lens.index("pub(super) enum Landing"):lens.index("impl Landing")]
    finish = lens[lens.index("    impl Motion {", bar):lens.index("    #[test]", bar)]
    focus = source("focus").split("// A click on an ordinary")[0]
    code = (
        inputs["HEADER"]
        + "mod focus {\n" + focus + "}\n"
        + landing.replace("pub(super) enum", "enum")
        + lens[first:hit] + lens[frame:bar].replace("#[cfg(test)]", "")
        + finish.replace("pub(super) fn", "fn")
    )
    fixture = (TABS / "trajectory/gpui/replay.rs").read_text()
    fixture = replace(fixture, "#[test]\nfn recorded()", "fn main()")
    # Read identical state after every movement, including those that
    # no longer request a paint. Keep the original frame sampling times.
    movement = replace(
        inputs["MOVE"], "motion.track(point(v(1), v(2)), t);",
        'println!("PAINT {}", motion.move_needs_paint(point(v(1), v(2)), t));',
    )
    fixture = replace(
        fixture, '"move" => motion.track(point(v(1), v(2)), at(values[0])),', movement
    )
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "spring.rs").write_text(source("spring"))
        (work / "elasticity.rs").write_text(source("navigation/elasticity"))
        (work / "trace.rs").write_text(code + fixture)
        subprocess.run(["rustc", "--edition=2024", "trace.rs", *flags], cwd=work, check=True)
        for name in inputs["STUDIES"]:
            contacts = TABS / name / "gpui/contacts.txt"
            lines = subprocess.check_output(
                [str(work / "trace")], env={"CONTACTS": str(contacts)}, text=True
            ).splitlines()
            requests = [x for x in lines if x.startswith("PAINT ")]
            state = [x for x in lines if not x.startswith("PAINT ")]
            rows = contacts.read_text().splitlines()
            counts = [sum(x.startswith(f"{tag} ") for x in rows) for tag in ("move", "check")]
            assert len(requests) == counts[0] > 0
            assert sum(x.startswith("POINT ") for x in state) == counts[0]
            assert sum(x.startswith("REPLAY ") for x in state) == counts[1] > 0
            yield name, counts, state, requests.count("PAINT true")


if __name__ == "__main__":
    dependencies = runpy.run_path(str(HERE.parent / "measure.py"))["dependencies"]
    flags = dependencies(inputs["ROOT"] / "Cargo.toml")
    rows = {}
    old, new = (controller(drag[key], flags) for key in ("BASE", "REVISED"))
    for before, after in zip(old, new, strict=True):
        assert before[:3] == after[:3], before[0]
        name, (moves, checks), state, requests = before
        rows[name] = dict(
            moves=moves, checks=checks, requests=[requests, after[3]],
            sha256=sha256("\n".join(state).encode()).hexdigest(),
        )
    print(json.dumps(rows, indent=2))
