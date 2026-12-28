"""Build the two checked-in motion modules together, then summarize paired times."""
import csv
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CASES = ("direct", "repeat", "alternate", "reduced")


def source(rev, module):
    return subprocess.check_output(
        ["git", "show", f"{rev}:crates/glassloom/src/{module}.rs"], cwd=HERE
    )


def measure(path):
    before, after = "81e88634c", "d16b59433"
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        spring = source(before, "spring")
        if spring != source(after, "spring"):
            raise ValueError("Both revisions must use the same spring implementation")
        (tmp / "spring.rs").write_bytes(spring)
        for rev, side in [(before, "before"), (after, "after")]:
            # Append a probe in the module so it can read private motion state.
            probe = b"""
impl GlassPairMotion {
    pub(super) fn at(&mut self, micros: u64, reduce: bool) -> (u32, u64, u64) {
        self.advance(self.start + Duration::from_micros(micros), reduce);
        (self.presented.to_bits(), self.speed.to_bits(), self.launch.to_bits())
    }
}
"""
            (tmp / f"{side}.rs").write_bytes(source(rev, "pair_motion") + probe)
        (tmp / "bench.rs").write_bytes((HERE / "bench.rs").read_bytes())
        subprocess.run(["rustc", "--edition=2024", "-O", "--cfg", "gpui_accesskit",
                        "bench.rs"], cwd=tmp, check=True)
        result = subprocess.check_output([tmp / "bench"], cwd=tmp)
        path.write_bytes(result)


def summarize(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 12 * len(CASES):
        raise ValueError("Expected twelve paired rounds per case")
    for case in CASES:
        a, b, ratios = [], [], []
        samples = [row for row in rows if row["case"] == case]
        for n, sample in enumerate(samples, 1):
            first = "before" if n % 2 else "after"
            if (int(sample["round"]), sample["first"]) != (n, first):
                raise ValueError(f"Unexpected order in {case}")
            a.append(float(sample["before_ns"]))
            b.append(float(sample["after_ns"]))
            if not all(math.isfinite(x) and x > 0 for x in (a[-1], b[-1])):
                raise ValueError("Invalid duration")
            ratios.append(a[-1] / b[-1])
        if len(ratios) != 12:
            raise ValueError(f"Incomplete {case}")
        print(f"| {case} | {median(a):.2f} | {median(b):.2f} | {median(ratios):.2f}× | "
              f"{sum(r > 1 for r in ratios)}/12 |")


if __name__ == "__main__":
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "paired.csv"
    if len(sys.argv) > 1:
        measure(output)
    summarize(output)
