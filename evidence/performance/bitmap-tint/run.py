"""Time the current tint helper against the original in-place loop on a copy."""
from pathlib import Path
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[3] / "crates/glassloom/src/bitmap.rs"

BENCH = r"""
use std::{hint::black_box, time::Instant};

#[inline(never)]
fn old(source: &[u8], color: [u8; 4]) -> Vec<u8> {
    let mut bytes = source.to_vec();
    for pixel in bytes.chunks_exact_mut(4) {
        let alpha = (u16::from(pixel[3]) * u16::from(color[3]) + 127) / 255;
        pixel.copy_from_slice(&[color[0], color[1], color[2], alpha as u8]);
    }
    bytes
}

#[inline(never)]
// CURRENT_HELPER

fn main() {
    for (w, h) in [(17, 17), (24, 24), (64, 40), (256, 256), (512, 512), (1920, 1080), (3840, 2160)] {
        let n = w * h;
        let mut state = 89381u32;
        let input: Vec<_> = (0..n * 4 + 1).map(|_| {
            state = state.wrapping_mul(1664525).wrapping_add(1013904223);
            (state >> 24) as u8
        }).collect();
        let source = &input[1..];
        for a in [0u8, 1, 127, 128, 187, 254, 255] {
            let c = [189, 70, 137, a];
            assert_eq!(old(source, c), tint_bgra(source, c));
        }
        for a in [128u8, 255] {
            let color = [189, 70, 137, a];
            let repeat = (3_000_000 / n).max(2);
            let mut data = [vec![], vec![]];
            let mut wins = 0;
            for trial in 0..25 {
                let mut trial_ns = [0.; 2];
                for i in 0..2 {
                    let k = i ^ (trial % 2);
                    let f = [old, tint_bgra][k];
                    let start = Instant::now();
                    for _ in 0..repeat {
                        black_box(f(black_box(source), black_box(color)));
                    }
                    trial_ns[k] = start.elapsed().as_nanos() as f64 / repeat as f64;
                    if trial >= 4 {
                        data[k].push(trial_ns[k]);
                    }
                }
                if trial >= 4 && trial_ns[1] < trial_ns[0] {
                    wins += 1;
                }
            }
            for d in &mut data {
                d.sort_by(f64::total_cmp);
            }
            println!("{w}x{h} a={a} ({repeat} calls per sample): old {:.2} ns, new {:.2} ns, {:.1}% less, {wins}/21 faster",
                     data[0][10], data[1][10], 100. * (1. - data[1][10] / data[0][10]));
        }
    }
}
"""


def main():
    source = SOURCE.read_text()
    start = source.index("fn tint_bgra(")
    helper = source[start:source.index("\n}", start) + 2]
    start = source.index("    fn tint_preserves_bgra_and_rounds_every_alpha_pair(")
    test = source[start:source.index("\n    }", start) + 6]
    rustc = ["rustc", "--edition=2024"]
    subprocess.run(["rustc", "--version"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "verify.rs").write_text(
            f"{helper}\n{test}\n#[test]\n"
            "fn tracked_equivalence_test() { tint_preserves_bgra_and_rounds_every_alpha_pair(); }\n"
        )
        (folder / "measure.rs").write_text(BENCH.replace("// CURRENT_HELPER", helper))
        for name, flag in (("verify", "--test"), ("measure", "-O")):
            subprocess.run([*rustc, flag, f"{name}.rs"], cwd=tmp, check=True)
            subprocess.run([folder / name], check=True)


if __name__ == "__main__":
    main()
