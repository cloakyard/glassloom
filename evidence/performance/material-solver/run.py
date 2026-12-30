"""Check saved runs or compare the native foreground solver with its previous implementation."""

import argparse
import csv
import io
import re
import subprocess
import tempfile
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILE = "crates/glassloom/src/calibration.rs"
BASE = "3e15a50d8f554bdcf2d7931e37dc3fcbb2be4364"
FEEDBACK_BASE = "2de4057799ca12d60ce13305773dca1bccb9fe61"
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
    # This helper became private when the press-feedback overload landed.
    solver = "    pub(crate) " + part(s, "fn surface_pair_in(", "    // Fit a single translucent fill")
    response = "pub(crate) " + part(s, "    fn surface_response(", "    pub(crate) fn button_strength(")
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
           .replace("surface_pair_with_feedback", "baseline_with_feedback")
           .replace("surface_luminance", "baseline_luminance")
           .replace("surface_response", "baseline_response")
           .replace("response_curve", "baseline_curve"))
    return (rgba() + calibration(current) + methods(current)
            + "mod old { use super::*;\n" + old + "}\n")


def capture(dest, base=BASE, *, held=False, faces=False):
    extended = base == FEEDBACK_BASE
    assert extended or not (held or faces)
    if dest.exists():
        raise SystemExit(f"Choose an unused path. {dest} already exists.")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "photo.rgb").write_bytes(photo_samples())
        (folder / "compare.rs").write_text((HERE / "compare.rs").read_text())
        source = implementation(base)
        flags = ["--cfg", "extended"] if extended else []
        if faces:
            flags.extend(["--cfg", "check_faces"])
        if held:
            button = (ROOT / "crates/glassloom/src/button.rs").read_text()
            constant = re.search(r"const SHARED_PRESS: u8 = [^;]+;", button).group()
            source += constant + "\n"
            flags.extend(["--cfg", "held"])
        (folder / "impl.rs").write_text(source)
        exe = folder / "bench"
        subprocess.run(["rustc", "-O", "--edition=2024", *flags, folder / "compare.rs", "-o", exe],
                       cwd=ROOT, check=True)
        data = subprocess.check_output([exe], text=True)
        for i in range(16):
            data += subprocess.check_output([exe, str(i)], text=True)
    report(data, extended=extended)
    with dest.open("x") as out:
        out.write(data)


def report(data, *, extended=False):
    rows = list(csv.DictReader(io.StringIO(data)))
    counts = {**CALLS, "cold": 1}
    trials = 311440
    if extended:
        counts["stripes"] = 450
        trials += 90
    assert len(rows) == 16 * len(counts)
    for name, calls in counts.items():
        group = [r for r in rows if r["case"] == name]
        assert [int(r["round"]) for r in group] == list(range(16))
        for row in group:
            assert int(row["calls"]) == calls
            assert int(row["checked"]) == (1 if name == "cold" else trials)
            assert int(row["before_ns"]) > 0 and int(row["after_ns"]) > 0
        times = [[int(r[k]) / calls for r in group] for k in ("before_ns", "after_ns")]
        a, b = map(median, times)
        wins = sum(x > y for x, y in zip(*times))
        print(f"{name} {a:.1f} → {b:.1f} ns, {a / b:.2f}× ({wins}/16)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--feedback", action="store_true",
                        help="Compare the current solver to the last version with press feedback")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use Python without -O to validate runs")
    if args.capture and not args.feedback:
        capture(args.capture)
    else:
        if not args.feedback:
            for name in ("timing.csv", "repeat.csv"):
                print(name)
                report((HERE / name).read_text())
        stems = [args.capture] if args.capture else [HERE / "feedback", HERE / "feedback-repeat"]
        for stem in stems:
            for faces in (False, True):
                for held in (False, True):
                    suffix = (".faces" if faces else "") + (".held" if held else "") + ".csv"
                    path = stem.with_suffix(suffix)
                    print(path.name)
                    if args.capture:
                        capture(path, FEEDBACK_BASE, held=held, faces=faces)
                    else:
                        report(path.read_text(), extended=True)
