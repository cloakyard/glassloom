"""Compare desktop editor queries with a pinned reference and regrade paired batches."""
import argparse
import csv
import io
from pathlib import Path
from statistics import median
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EDITOR = Path("crates/glassloom/src/editor.rs")
BEFORE = "fee3d4d77fff7cab5a7503fc88db5485b8003920"
INPUTS = {
    "search": 4, "marked": 10, "address": 20, "caption": 29,
    "paragraph": 1640, "english": 64800, "mixed": 66000, "ideographs": 62000,
}
ACTIONS = ["select", "report", "read", "prefix"]


def implementation(source, previous):
    # Use exactly the range conversions and unmasked text_for_range body
    # compiled by Glassloom, without bringing in GPUI or platform adapters.
    if previous:
        helpers = source[source.index("fn byte(text:"):source.index("impl Editor {")]
        methods = source[source.index("    pub(crate) fn bytes("):source.index("    pub(crate) fn trailing_edge(")]
    else:
        helpers = "mod utf16;"
        methods = source[source.index("    pub(crate) fn resolve_range("):source.index("    pub(crate) fn len_utf16(")]
    handler = source[source.index("            fn text_for_range("):source.index("            fn selected_text_range(")]
    body = handler.split("                }\n", 1)[1].replace("self.editor.", "self.")
    return f"""use std::ops::Range;
{helpers}
pub struct Editor {{ pub text: String }}
impl Editor {{
{methods}
pub fn read(&self, range: Range<usize>, actual: &mut Option<Range<usize>>) -> Option<String> {{
{body}
}}
"""


def capture(target):
    if target.exists():
        raise SystemExit(f"Choose an unused output file. {target} already exists.")
    previous = subprocess.check_output(
        ["git", "show", f"{BEFORE}:{EDITOR.as_posix()}"], cwd=ROOT, text=True
    )
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        (tmp / "before.rs").write_text(implementation(previous, True))
        (tmp / "after.rs").write_text(implementation((ROOT / EDITOR).read_text(), False))
        (tmp / "after").mkdir()
        (tmp / "after/utf16.rs").write_bytes((ROOT / EDITOR.with_suffix("") / "utf16.rs").read_bytes())
        (tmp / "compare.rs").write_bytes((HERE / "compare.rs").read_bytes())
        subprocess.run(["rustc", "--edition=2024", "-O", "compare.rs"], check=True, cwd=tmp)
        data = subprocess.check_output([tmp / "compare"], text=True)
    report(data)
    with target.open("x") as out:
        out.write(data)


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == len(INPUTS) * len(ACTIONS) * 12
    print("Compared 131,072 requests plus each timed input", flush=True)
    for name, size in INPUTS.items():
        for action in ACTIONS:
            pair = [r for r in rows if r["input"] == name and r["action"] == action]
            assert [int(r["round"]) for r in pair] == list(range(12))
            count = 65536 if action == "prefix" else min(131072, max(64, 2_000_000 // size))
            samples = []
            for row in pair:
                assert int(row["bytes"]) == size and int(row["count"]) == count
                assert int(row["checked"]) == 131072
                a, b = int(row["before_ns"]) / count, int(row["after_ns"]) / count
                assert min(a, b) > 0
                samples.append((a, b))
            a, b = map(median, zip(*samples))
            print(f"{name:12} {size:6} {action:7} {a:10.2f} → {b:10.2f} ns  "
                  f"{a/b:6.2f}×  {sum(a > b for a, b in samples):2}/12 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    options = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to check the evidence")
    if options.capture:
        capture(options.capture)
    else:
        a, b = [(HERE / name).read_text() for name in ("timing.csv", "repeat.csv")]
        assert a != b
        report(a)
        report(b)
