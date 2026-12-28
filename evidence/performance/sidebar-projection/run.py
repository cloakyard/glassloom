"""Compare two Rust sidebar projections with AppKit and GPUI painting excluded."""
import argparse
import csv
from io import StringIO
from pathlib import Path
import shutil
from statistics import median
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = "a4addaf8af569abcf7b665fe90d9407ee4e78254"


def section(source, start, end):
    left = source.index(start)
    return source[left:source.index(end, left)]


def extract(stage, version):
    def read(name):
        path = "crates/glassloom/src/" + name + ".rs"
        if version == "after":
            return (ROOT / path).read_text()
        return subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT, text=True)

    model, peer = read("list"), read("outline_access")
    (stage / (version + ".rs")).write_text(
        section(model, "/// Host-owned selection", "type Change =")
        + section(peer, "#[repr(C)]\n#[derive(Default)]\nstruct Rect", "impl From<Bounds")
        + section(peer, "#[repr(C)]\n#[derive(Default)]\nstruct Record", "impl Part")
        + section(peer, "pub(crate) struct Row {", "type Handler ="))
    # Use each renderer's actual flattening, heading lookup and AX selection
    # setup. Skip the drawing closures and native peer registration.
    start = "let label = tree_label(&self.sections);"
    setup = section(model, start, "let outline = crate::outline_access::Outline")
    setup = setup[len(start):setup.rindex("#[cfg")].replace("self.sections", "sections")
    setup += section(model, "let headings", "let change = self.change;")
    setup += section(model, "let model = navigation.clone();", "let viewport = reader.clone();")
    (stage / (version + "_setup.rs")).write_text(
        "fn project(sections: Vec<GlassListSection>, state: Rc<GlassListState>)"
        " -> (Rc<Vec<Line>>, Vec<usize>, Rc<Vec<usize>>, Rows) {\n"
        + setup.replace("crate::outline_access::", "") + "(lines, headings, slots, rows)\n}")


def capture():
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for version in ("before", "after"):
            extract(stage, version)
        shutil.copyfile(HERE / "compare.rs", stage / "compare.rs")
        subprocess.run(["rustc", "--edition=2024", "-O", "compare.rs"], check=True, cwd=stage)
        return subprocess.check_output([stage / "compare"], text=True)


def report(data):
    rows = list(csv.DictReader(StringIO(data)))
    assert len(rows) == 3 * 6 * 12
    for size in (32, 512, 8192):
        for case in ("visible", "offscreen", "expanded", "hidden", "moving", "disclosure"):
            samples = [r for r in rows if int(r["rows"]) == size and r["case"] == case]
            assert [int(r["round"]) for r in samples] == list(range(12))
            count = 32768 // size
            for r in samples:
                assert int(r["iterations"]) == count
                assert int(r["before_maps"]) == (0 if case == "visible" else count)
                assert int(r["after_maps"]) == 0
                assert int(r["before_updates"]) == count
                assert int(r["after_updates"]) == (count if case in ("moving", "disclosure") else 1)
                assert int(r["before_ns"]) > 0 and int(r["after_ns"]) > 0
            pairs = [(int(r["before_ns"]) / count, int(r["after_ns"]) / count) for r in samples]
            a, b = map(median, zip(*pairs))
            saving = median(100 * (1 - y / x) for x, y in pairs)
            print(f"{size:4} {case:9} {a:9.1f} → {b:9.1f} ns   {saving:5.1f}%   "
                  f"{sum(y < x for x, y in pairs)}/12 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Write a new comparison to an unused path")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.capture:
        data = capture()
        report(data)
        with args.capture.open("x") as output:
            output.write(data)
    else:
        first, repeat = ((HERE / name).read_text() for name in ("timing.csv", "repeat.csv"))
        assert first != repeat, "Expected two independent captures"
        print("First")
        report(first)
        print("Repeat")
        report(repeat)
