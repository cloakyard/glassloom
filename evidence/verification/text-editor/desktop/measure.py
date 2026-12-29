"""Time the formatting methods at two revisions, without building the rendering stack."""
import json
from pathlib import Path
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]
PATH = "crates/glassloom/src/editor/format.rs"
REVISIONS = ["988733ce2^", "988733ce2"]
HEADER = """
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub enum TextAlign { #[default] Left, Center, Right }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CheckState { Off, On, Mixed }
impl From<bool> for CheckState {
    fn from(on: bool) -> Self { if on { Self::On } else { Self::Off } }
}
"""
BENCH = """
}
pub fn run(length: usize, operation: &str, count: usize) -> f64 {
    use std::hint::black_box;
    let mut f = Formats::default();
    // Each byte belongs to a distinct non-plain run. Bold is mixed from
    // the second run onward. Underline is on for the entire selection.
    for i in 0..length {
        push(Rc::make_mut(&mut f.spans), i..i+1,
             GlassTextAttributes { bold: i % 2 == 0, italic: false, underline: true });
    }
    assert_eq!(f.state(0..length, Command::Bold), CheckState::Mixed);
    assert_eq!(f.state(0..length, Command::Underline), CheckState::On);
    assert!(f.changed(length, 0..length, Command::Clear).spans.is_empty());
    let start = std::time::Instant::now();
    if operation == "clear" {
        for _ in 0..count {
            black_box(black_box(&f).changed(length, 0..length, black_box(Command::Clear)));
        }
    } else {
        let command = if operation == "mixed" { Command::Bold } else { Command::Underline };
        for _ in 0..count {
            black_box(black_box(&f).state(0..length, black_box(command)));
        }
    }
    start.elapsed().as_secs_f64() * 1e9 / count as f64
}
}
"""
MAIN = """
fn main() {
    for (length, count) in [(8, 250_000), (4096, 1200)] {
        for operation in ["mixed", "uniform", "clear"] {
            for i in 0..14 {
                let mut runs = [before::run, after::run];
                if i % 2 == 1 { runs.reverse(); }
                let mut values = runs.map(|run| run(length, operation, count));
                if i % 2 == 1 { values.reverse(); }
                if i >= 2 {
                    println!("{length} {count} {operation} {} {}", values[0], values[1]);
                }
            }
        }
    }
}
"""


def code(revision, module):
    text = subprocess.check_output(["git", "show", f"{revision}:{PATH}"], cwd=ROOT, text=True)
    # Only alignment and checked-state enums come from outside this module.
    # Keep all run traversal, mutation and allocation from the pinned source.
    body = text[text.index("use std::"):text.index("    // Replacements are ordered")]
    return "mod " + module + " {\n" + HEADER + body + BENCH


def measure():
    src = "".join(code(rev, name) for rev, name in zip(REVISIONS, ["before", "after"])) + MAIN
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "study.rs"
        path.write_text(src)
        binary = path.with_suffix("")
        subprocess.run(["rustc", "--edition=2024", "-Adead_code", "-O", str(path), "-o", str(binary)],
                       check=True)
        output = subprocess.check_output([binary], text=True)
    series = {}
    for line in output.splitlines():
        length, count, operation, before, after = line.split()
        case = series.setdefault((length, operation), dict(runs=int(length), query=operation, count=int(count),
                                                          before=[], after=[]))
        case["before"].append(round(float(before), 2))
        case["after"].append(round(float(after), 2))
    for case in series.values():
        case["medianNs"] = [round(statistics.median(case[k]), 2) for k in ("before", "after")]
    return dict(revisions=REVISIONS, rustc=subprocess.check_output(["rustc", "-V"], text=True).strip(),
                measurements=list(series.values()))


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
