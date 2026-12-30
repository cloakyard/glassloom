"""Check saved runs or compare the native foreground solver with its previous implementation."""

import argparse
import csv
import io
import subprocess
import tempfile
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILE = "crates/glassloom/src/calibration.rs"
BASE = "3e15a50d8f554bdcf2d7931e37dc3fcbb2be4364"
CALLS = dict(single=29440, split=14400, covered=14400, photo=240, grid=400, uniform=400)


def part(s, start, end):
    i = s.index(start)
    return s[i:s.index(end, i)]


def photo_samples():
    from PIL import Image

    # Eight by eight pixel centers in a 160 × 48 label moving across the photo.
    data = bytearray()
    for name in ("coffee", "camera", "rocket", "chelsea"):
        with Image.open(ROOT / f"reference/groups/{name}.png") as image:
            rgb = image.convert("RGB")
            for frame in range(6):
                left = (image.width - 160) * frame // 5
                top = (image.height - 48) // 2
                for y in range(top + 3, top + 48, 6):
                    for x in range(left + 10, left + 160, 20):
                        data.extend(rgb.getpixel((x, y)))
    assert len(data) == 24 * 64 * 3
    return data


def calibration(s):
    profile = part(s, "macro_rules! parameters", "pub(crate) fn solid_host")
    profile += part(s, "#[derive(Clone, Copy)]\npub(crate) struct SurfaceLight",
                    "/// The light and dark glass")
    values = part(s, "    pub fn value(", "\n}\n\nconst HEADER")
    return profile + "impl GlassCalibration {\n" + values + "\n}\n"


def methods(s):
    helpers = part(s, "pub(crate) fn solid_host", "pub(crate) fn contrasting_ink")
    solver = part(s, "    pub(crate) fn surface_pair_in(", "    // Fit a single translucent fill")
    response = part(s, "    fn surface_response(", "    pub(crate) fn button_strength(")
    return helpers + "impl GlassCalibration {\n" + solver + response + "}\n"


def rgba():
    color = (ROOT / ".deps/gpui/src/color.rs").read_text()
    return (part(color, "pub fn rgb(", "/// Convert an RGBA")
            + part(color, "#[derive(PartialEq, Clone, Copy, Default)]", "impl fmt::Debug")
            + part(color, "impl Rgba {", "impl From<Rgba> for u32"))


def implementation(base=BASE):
    current = (ROOT / FILE).read_text()
    previous = subprocess.check_output(["git", "show", f"{base}:{FILE}"], cwd=ROOT, text=True)
    assert calibration(previous) == calibration(current)
    old = (methods(previous)
           .replace("surface_pair_in", "baseline")
           .replace("surface_luminance", "baseline_luminance")
           .replace("surface_response", "baseline_response"))
    return (rgba() + calibration(current) + methods(current)
            + "mod old { use super::*;\n" + old + "}\n")


def capture(dest, base=BASE):
    if dest.exists():
        raise SystemExit(f"Choose an unused path. {dest} already exists.")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "photo.rgb").write_bytes(photo_samples())
        (folder / "compare.rs").write_text((HERE / "compare.rs").read_text())
        (folder / "impl.rs").write_text(implementation(base))
        exe = folder / "bench"
        subprocess.run(["rustc", "-O", "--edition=2024", folder / "compare.rs", "-o", exe],
                       cwd=ROOT, check=True)
        data = subprocess.check_output([exe], text=True)
        for i in range(16):
            data += subprocess.check_output([exe, str(i)], text=True)
    report(data)
    with dest.open("x") as out:
        out.write(data)


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == 16 * (len(CALLS) + 1)
    for name, calls in {**CALLS, "cold": 1}.items():
        group = [r for r in rows if r["case"] == name]
        assert [int(r["round"]) for r in group] == list(range(16))
        for row in group:
            assert int(row["calls"]) == calls
            assert int(row["checked"]) == (1 if name == "cold" else 311440)
            assert int(row["before_ns"]) > 0 and int(row["after_ns"]) > 0
        times = [[int(r[k]) / calls for r in group] for k in ("before_ns", "after_ns")]
        a, b = map(median, times)
        wins = sum(x > y for x, y in zip(*times))
        print(f"{name} {a:.1f} → {b:.1f} ns, {a / b:.2f}× ({wins}/16)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use Python without -O to validate runs")
    if args.capture:
        capture(args.capture)
    else:
        for name in ("timing.csv", "repeat.csv"):
            print(name)
            report((HERE / name).read_text())
