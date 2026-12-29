"""Compare the two alternating-batch caches and freshly computed transfer plans."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
GROUPS = HERE.parent
CASES = {"groups": GROUPS / "batches.rs", "motion": GROUPS.parent / "bench.rs"}
ROOT = GROUPS.parents[5]
BASE = "785ffaced2bce02d646fdb11f1e5356c2f10a13d"


def capture(output):
    output.mkdir()
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for folder in ("before", "after"):
            (stage / folder).mkdir()
            for name in ("glass_region.rs", "glass_sampling.rs"):
                path = stage / folder / name
                if folder == "before":
                    path.write_bytes(subprocess.check_output(
                        ["git", "show", f"{BASE}:patches/{name}"], cwd=ROOT
                    ))
                else:
                    shutil.copyfile(ROOT / "patches" / name, path)
        checks = {key: GROUPS.parent / key / "check.rs" for key in ("prefix", "coverage")}
        for name, source in {**checks, **CASES}.items():
            shutil.copyfile(source, stage / "study.rs")
            subprocess.run(["rustc", "--edition=2024", "-O", "study.rs", "-o", "bench"],
                           cwd=stage, check=True)
            data = subprocess.check_output([stage / "bench"])
            if name in CASES:
                (output / f"{name}.csv").write_bytes(data)
            else:
                print(name, data.decode().strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--capture", action="store_true", help="Create a new results directory")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Do not disable assertions")
    if args.capture:
        capture(args.folder)
    for key, path in CASES.items():
        report = runpy.run_path(str(path.with_name("measure.py")))["report"]
        report(args.folder / f"{key}.csv")
