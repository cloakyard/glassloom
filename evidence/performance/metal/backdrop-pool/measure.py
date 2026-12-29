"""Compare GPUI's Metal snapshot pool against the previous renderer offscreen."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PATCH = ROOT / "patches/gpui-0.2.2-metal-backdrops.patch"
SCAN = ROOT / "patches/gpui-0.2.2-metal-backdrop-scan.patch"
PLAN = ROOT / "patches/gpui-0.2.2-metal-plan.patch"
VIEWS = ROOT / "patches/gpui-0.2.2-metal-mip-views.patch"
RENDERER = Path("src/platform/mac/metal_renderer.rs")


def segment(text, begin, end):
    start = text.index(begin)
    return text[start:text.index(end, start)]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(work, tree, profile):
    installed = tree / RENDERER
    prior = work / RENDERER
    prior.parent.mkdir(parents=True)
    prior.write_bytes(installed.read_bytes())
    current = installed.read_text()
    # Reverse later edits to the pool entry and caller before the baseline.
    for patch in (VIEWS, PLAN, SCAN, PATCH):
        subprocess.run(["patch", "-sR", "-p1", "-i", patch], cwd=work, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    template = (HERE / "probe.rs").read_text()
    entry = segment(current, "struct GlassBackdrop {", "pub(crate) struct MetalRenderer")
    entry = ("use metal::{NSRange, foreign_types::ForeignType};\n"
             "use objc::{msg_send, sel, sel_impl};\n" + entry)
    template = template.replace("// ENTRY", entry)
    for key, renderer in [("BEFORE", prior.read_text()), ("AFTER", current)]:
        method = segment(renderer, "    fn snapshot_backdrop(", "    fn draw_quads(")
        assert template.count("// " + key) == 1
        template = template.replace("// " + key, method)
    (work / "probe.rs").write_text(template)
    for filename in ("glass_region.rs", "glass_sampling.rs"):
        (work / filename).write_bytes(installed.with_name(filename).read_bytes())
    flags = []
    dirs = [*profile.glob("build/*/*/out"), *profile.glob("build/*/out"), profile / "deps"]
    for path in dirs:
        flags.extend(["-L", f"dependency={path}", "-L", f"native={path}"])
    for name in ("metal", "objc"):
        matches = [path for d in dirs for path in d.glob(f"lib{name}-*.rlib")]
        if len(matches) != 1:
            raise ValueError(f"Expected one {name} library in {profile}, found {len(matches)}")
        flags.extend(["--extern", f"{name}={matches[0]}"])
    subprocess.run(["rustc", "--edition=2024", "-O", "probe.rs", "-o", "probe", *flags],
                   cwd=work, check=True)
    return {name: digest(p) for name, p in [
        ("template", HERE / "probe.rs"), ("before", prior), ("after", installed),
        ("patch", PATCH), ("scan", SCAN), ("views", VIEWS), ("plan", PLAN),
        ("probe", work / "probe.rs"), ("planner", work / "glass_region.rs"),
        ("sampling", work / "glass_sampling.rs"),
    ]}


def check(report):
    assert report["verified"] == dict(comparisons=89, levels=433, bytes=77372608)
    assert report["columns"] == [
        "firstAfter", "snapshots", "beforeNs", "afterNs", "beforeAllocations",
        "afterAllocations", "beforeRetainedBytes", "afterRetainedBytes",
    ]
    assert report["batch"] in ("frame", "bulk")
    assert report["sha256"]["before"] != report["sha256"]["after"]
    assert report["sha256"]["patch"] == digest(PATCH)
    assert report["sha256"]["scan"] == digest(SCAN)
    if "views" in report["sha256"]:
        assert report["sha256"]["views"] == digest(VIEWS)
        assert report["sha256"]["plan"] == digest(PLAN)
        assert report["sha256"]["template"] == digest(HERE / "probe.rs")
    else:
        # c5129a199 used the planner's original full aligned blits.
        assert report["sha256"]["template"] == "7fb853f4d8094a8fe698298361893819b9d6220de5c74924eac43c76ef73aaab"
    pairs = report["pairs"]
    assert list(pairs) == ["1", "4", "5", "6", "8", "9", "10", "12", "16"]
    for key, rows in pairs.items():
        sizes = int(key)
        assert len(rows) == 20 and all(type(n) is int for row in rows for n in row)
        for i, (first, count, before, after, old, new, old_bytes, new_bytes) in enumerate(rows):
            assert first == i % 2 and count == sizes * (96 // sizes)
            assert before > 0 and after > 0 and old_bytes > 0 and new_bytes > 0
            assert old == (count if sizes > 4 else 0)
            allocations = {9: 2, 10: 3, 12: 6, 16: 12}.get(sizes, 0)
            assert new == allocations * (count // sizes), (sizes, new)
        print(key, "sizes", *[round(median(r[c] / r[1] for r in rows)) for c in [2, 3]],
              "ns per snapshot", sum(r[3] < r[2] for r in rows), "/ 20 faster",
              f"{100 * median(1-r[3]/r[2] for r in rows):+.1f}% median paired reduction")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--profile", type=Path, default=ROOT / "target/debug")
    parser.add_argument("--gpui", type=Path, default=ROOT / ".deps/gpui")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--bulk", action="store_true", help="Encode all sampled snapshots into one buffer")
    parser.add_argument("--verify", action="store_true", help="Check pixels and eviction without timing")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Validation requires Python without -O")
    if args.output is None and (args.check or not args.verify):
        parser.error("A JSON path is required for recording or checking timings")
    if args.check:
        return check(json.loads(args.output.read_text()))
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch).resolve()
        sha = build(work, args.gpui.resolve(), args.profile.resolve())
        cmd = [work / "probe"] + (["--verify"] if args.verify else [])
        if args.bulk:
            cmd.append("--bulk")
        gpu, verified, *lines = subprocess.check_output(cmd, cwd=work, text=True).splitlines()
    if args.verify:
        assert verified == "verified 89 433 77372608"
        print(gpu, verified)
        return
    pairs = {}
    for line in lines:
        tag, sizes, *data = line.split()
        assert tag == "pair"
        pairs.setdefault(sizes, []).append(list(map(int, data)))
    _, samples, levels, byte_count = verified.split()

    def version(*args):
        return subprocess.check_output(args, text=True).strip()

    report = dict(gpu=gpu, batch="bulk" if args.bulk else "frame", os=version("sw_vers", "-productVersion"),
                  build=version("sw_vers", "-buildVersion"), rust=version("rustc", "--version"),
                  metalValidation=os.environ.get("MTL_DEBUG_LAYER") == "1", sha256=sha,
                  verified=dict(comparisons=int(samples), levels=int(levels), bytes=int(byte_count)),
                  columns=["firstAfter", "snapshots", "beforeNs", "afterNs", "beforeAllocations",
                           "afterAllocations", "beforeRetainedBytes", "afterRetainedBytes"], pairs=pairs)
    check(report)
    # Keep the sample arrays small enough to read one pair per line.
    keys = json.dumps({k: v for k, v in report.items() if k != "pairs"}, indent=2)
    lines = [keys[:-2] + ',', '  "pairs": {']
    for i, (key, rows) in enumerate(pairs.items()):
        lines.append(f'    "{key}": [')
        lines.append(",\n".join("      " + json.dumps(row) for row in rows))
        lines.append("    ]" + ("," if i + 1 < len(pairs) else ""))
    lines += ["  }", "}", ""]
    text = "\n".join(lines)
    assert json.loads(text) == report
    args.output.write_text(text)


if __name__ == "__main__":
    main()
