"""Compare material appearance decisions with the continuous sRGB implementation."""

import argparse
import csv
import io
import subprocess
import tempfile
from pathlib import Path
from statistics import median

import run

BASE = "5b7701d72f8bb375e359d93f82d2b8bfdaa9a180"
HISTORY = "crates/glassloom/src/adaptive_material.rs"
CASES = ("single", "split", "photo", "gradient", "mixed", "uniform", "invalid", "paired")


def history(source):
    return (run.part(source, "const DARK_LIMIT", "// END shared material defaults")
            + "#[derive(Clone, Copy, Default)]\n"
            + run.part(source, "pub struct GlassMaterialHistory", "#[cfg(test)]"))


def generate():
    def baseline(path):
        return subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=run.ROOT, text=True)

    source = run.implementation(BASE)
    source += history((run.ROOT / HISTORY).read_text())
    source += "mod baseline { use super::*;\n"
    return source + history(baseline(HISTORY)) + "}\n"


def capture():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "photo.rgb").write_bytes(run.photo_samples())
        (tmp / "history.rs").write_text((run.HERE / "history.rs").read_text())
        (tmp / "impl.rs").write_text(generate())
        exe = tmp / "history"
        subprocess.run(["rustc", "--edition=2024", "-O", tmp / "history.rs", "-o", exe], check=True)
        return subprocess.check_output([exe], text=True)


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == 16 * len(CASES)
    for name in CASES:
        series = [row for row in rows if row["case"] == name]
        assert [int(r["round"]) for r in series] == list(range(16))
        calls = 24 * (24 if name == "paired" else 160 if name in ("single", "split") else 60)
        assert all(int(r["calls"]) == calls and int(r["checks"]) == 65536 for r in series)
        a, b = [[int(r[k]) / calls for r in series] for k in ("before_ns", "after_ns")]
        assert min(a + b) > 0
        print(f"{name}: {median(a):.1f} → {median(b):.1f} ns, {median(a)/median(b):.2f}×,",
              sum(x > y for x, y in zip(a, b)), "of 16 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable result checks.")
    if args.capture:
        run.capture(args.capture.with_suffix(".solver.csv"), BASE)
        data = capture()
        report(data)
        with args.capture.open("x") as f:
            f.write(data)
    else:
        for name in ("history.csv", "history-repeat.csv"):
            print(name)
            run.report((run.HERE / name).with_suffix(".solver.csv").read_text())
            report((run.HERE / name).read_text())
