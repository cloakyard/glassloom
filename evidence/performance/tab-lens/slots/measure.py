"""Compare the two positional tab controllers on saved iOS and iPadOS 27.3 input."""
from pathlib import Path
from statistics import median
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REVISIONS = {"before": "2638a0521", "after": "c1576ca27"}
STUDIES = ("return", "flick", "span", "clearance", "trajectory")


def source(rev, file):
    return subprocess.check_output(
        ["git", "show", f"{rev}:crates/glassloom/src/{file}.rs"], cwd=ROOT, text=True)


def build(work, profile, revisions):
    # Compile the actual input and sampling methods, excluding window painting.
    for name, rev in revisions.items():
        folder = work / name
        folder.mkdir()
        lens = source(rev, "navigation/lens")
        drag = source(rev, "navigation/lens/drag")
        (folder / "mod.rs").write_text(
            "use super::*; mod elasticity; use elasticity::*;\n"
            + lens[lens.index("/// Interaction feedback"):lens.index("// Both devices own")]
            + lens[lens.index("// The floating lens"):lens.index("impl Landing")]
            + lens[lens.index("#[derive(Clone, Copy, Debug, PartialEq)]"):lens.index("pub(super) struct BarLens")]
            + drag[drag.index("/// Visual state only"):drag.index("    /// Sample once per GPUI")]
            + drag[drag.index("    /// Supply the full"):drag.index("#[cfg(test)]")]
            + '\ninclude!("../replay.rs");')
        (folder / "elasticity.rs").write_text(source(rev, "navigation/elasticity"))
    focus = source(revisions["before"], "focus")
    (work / "focus.rs").write_text("use gpui::{FocusHandle, Window};\n" +
                                 focus[focus.index("/// GPUI notifies"):focus.index("// A click")])
    springs = {source(rev, "spring") for rev in revisions.values()}
    if len(springs) != 1:
        raise ValueError("Expected the same spring in both builds")
    (work / "spring.rs").write_text(springs.pop())
    for file in ("bench.rs", "replay.rs"):
        shutil.copy(HERE / file, work)
    gpui, = profile.rglob("libgpui-*.rlib")
    paths = {p.parent for p in profile.rglob("lib*.*")}
    subprocess.run(["rustc", "--edition=2024", "-O", "bench.rs", "--extern", f"gpui={gpui}",
                    *(f"-Ldependency={p}" for p in sorted(paths))], cwd=work, check=True)


def grade(label, rows):
    pairs = {}
    for row in rows.splitlines():
        run, order, version, count, elapsed = map(int, row.split(","))
        key = run, version
        if (run not in range(2, 14) or version not in (0, 1) or order != (run + version) % 2
                or count != 8386 * 16 or elapsed <= 0 or key in pairs):
            raise ValueError(row)
        pairs[key] = elapsed / count
    if len(pairs) != 24:
        raise ValueError("Expected twelve pairs")
    a, b = ([pairs[i, v] for i in range(2, 14)] for v in range(2))
    delta = [1 - y / x for x, y in zip(a, b)]
    print(f"{label} {median(a):.2f} to {median(b):.2f} ns per sample, "
          f"median paired reduction {median(delta):.1%}, faster in {sum(d > 0 for d in delta)}/12",
          file=sys.stderr)


def compare(archive, revisions):
    if len(sys.argv) == 1:
        for label in ("first", "repeat"):
            grade(label, (archive / f"{label}.csv").read_text())
    else:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            build(work, Path(sys.argv[1]).resolve(), revisions)
            tabs = ROOT / "evidence/interaction/apple-27/tabs"
            contacts = "".join((tabs / s / "gpui/contacts.txt").read_text() for s in STUDIES)
            result = subprocess.check_output([str(work / "bench")], input=contacts, text=True)
            grade("live", result)
            print(result, end="")


if __name__ == "__main__":
    compare(HERE, REVISIONS)
