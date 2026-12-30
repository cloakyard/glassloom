"""Compare desktop table layouts from the checkout and its previous implementation."""
import csv
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODEL = Path("crates/glassloom/src/table")
BASELINE = "7cf524d62"


def run():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        shutil.copyfile(HERE / "compare.rs", work / "compare.rs")
        for build in ("before", "after"):
            (work / "table" / build).mkdir(parents=True)
            for src, out in (("model.rs", build + ".rs"), ("model/reorder.rs", build + "/reorder.rs")):
                path = MODEL / src
                code = (subprocess.check_output(["git", "show", f"{BASELINE}:{path}"], cwd=ROOT)
                        if build == "before" else (ROOT / path).read_bytes())
                (work / "table" / out).write_bytes(code)
        subprocess.run(["rustc", "--edition", "2024", "-O", "compare.rs"], cwd=work, check=True)
        return subprocess.check_output([work / "compare"], text=True)


def report(data):
    pairs = defaultdict(list)
    for row in csv.DictReader(data.splitlines()):
        key = int(row["columns"]), row["mode"]
        pair = (float(row["before_ns"]), float(row["after_ns"]))
        assert 0 < min(pair) <= max(pair) < float('inf')
        assert int(row["batch"]) == len(pairs[key])
        assert int(row["frames"]) >= 1024
        pairs[key].append(pair)
    expected = {(n, mode) for n in (4, 12, 48)
                for mode in ("cold", "default", "saved", "window", "divider", "alternate")}
    assert set(pairs) == expected and all(len(rows) == 12 for rows in pairs.values())
    for key, rows in pairs.items():
        before, after = map(median, zip(*rows))
        print(*key, f"{before:.2f} → {after:.2f} ns, {before/after:.2f}×",
              f"{sum(b<a for a,b in rows)}/12 faster", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1:] == ["--recorded"]:
        for name in ("timing.csv", "repeat.csv"):
            report((HERE / name).read_text())
    elif not sys.argv[1:]:
        data = run()
        report(data)
        print(data, end="")
    else:
        raise SystemExit("Use --recorded or no arguments")
