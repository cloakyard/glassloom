"""Grade width over time from matching 2× ScreenCaptureKit slider crops."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import recorded_frames

# End position relative to window center, number of pointer commands, requested interval.
PLAN = {"rest": (0, 1, 0), "lift": (0, 1, 0), "slow": (60, 12, 40), "fast": (-60, 12, 16),
        "out": (36, 8, 16), "back": (-36, 6, 16), "release": (-36, 1, 0),
        "relift": (-36, 1, 0), "return": (0, 6, 20), "drop": (0, 1, 0)}
BASELINE = Path(__file__).resolve().parents[1]/"evidence/interaction/slider/motion/before"


SAMPLE_ROW = 32  # 4 pt above the track at 2×.


def raw_measurement_rows(folder, count):
    """Read the exact scoring pixels from the capture, ignoring any existing sidecars."""
    raw = folder / "frames.bgra"
    if raw.is_file():
        pixels = np.memmap(raw, dtype=np.uint8, mode="r")
    else:
        with gzip.open(folder / "frames.bgra.gz", "rb") as stream:
            pixels = np.frombuffer(stream.read(count * 400 * 80 * 4 + 1), dtype=np.uint8)
    if pixels.size != count * 400 * 80 * 4:
        raise ValueError(f"Frame length does not match the clock in {folder}")
    return pixels.reshape(count, 80, 400, 4)[:, SAMPLE_ROW, :, 2::-1]


def pack_rows(root, modes):
    """Skip full-frame atlas encoding for tracking and travel measurements."""
    destination = root / "rows"
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        for order in ("first", "reverse"):
            for theme in ("light", "dark"):
                for mode in ("swiftui", *modes):
                    path = Path(order) / theme / mode
                    source, target = root / path, Path(scratch) / path
                    info = json.loads((source / "timeline.json").read_text())
                    rows = raw_measurement_rows(source, len(info["frames_ms"]))
                    target.mkdir(parents=True)
                    Image.fromarray(rows).save(target / "sections.png")
                    for name in ("timeline.json", "settled.png"):
                        shutil.copyfile(source / name, target / name)
        Path(scratch).rename(destination)
    print("Slider measurement rows:", destination)
    return destination


def section(frame):
    # Use the same cut as the still study, 4 pt above the track.
    return thumb_row(frame[SAMPLE_ROW])


def thumb_row(row, *, width_limits=(15, 35)):
    row = row.astype(float)
    xs = np.flatnonzero(np.abs(row - np.median(row[:16], axis=0)).max(axis=1) > 15)
    assert len(xs) and xs[0] > 0 and xs[-1] < 399, "Missing or clipped thumb"
    width = float(xs[-1] + 1 - xs[0]) / 2
    assert width_limits[0] <= width <= width_limits[1], ("Invalid thumb width", width)
    return width, float(xs[0] + xs[-1] + 1 - 400) / 4


class Recording:
    def __init__(self, path, theme, *, compact=False):
        info = json.loads((path/"timeline.json").read_text())
        assert info["key"] and info["dark"] == (theme == "dark") and info["scale"] == 2
        assert info["windowHeightPx"] in (680, 682)
        assert not any(info[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
        assert abs(info["final"]-5000) <= 50, "Wrong final slider value"
        self.os = info["os"]
        self.times = np.array(info["frames_ms"])
        assert np.all(np.diff(self.times) > 0) and self.times[0] < 150, "Invalid presentation times"
        # Compact evidence can retain just the lossless measurement row.
        # Never let a sidecar hide a stale or broken full capture.
        sections = path / "sections.png"
        if compact and sections.exists() and not any((path / name).exists() for name in
                                                      ("frames.bgra", "frames.webp", "frame-index.bin")):
            self.frames = None
            with Image.open(sections) as image:
                assert image.size == (400, len(self.times)) and image.mode == "RGB", "Invalid motion rows"
                self.rows = np.asarray(image)
        else:
            self.frames = recorded_frames(path, len(self.times), dimensions=(400, 80), compact=compact)
            self.rows = self.frames[:, SAMPLE_ROW]
        self.width, self.center = np.array([thumb_row(row) for row in self.rows]).T
        self.events = {}
        last, x = 0, 0
        for (name, (end, count, interval)), event in zip(PLAN.items(), info["events"], strict=True):
            times = np.asarray(event["times"])
            assert event["name"] == name and event["from"] == x + 180 and event["to"] == end + 180
            assert len(times) == count and last <= times[0] <= times[-1] < event["end"]
            if count > 1:
                assert np.all((np.diff(times) >= interval - 1) & (np.diff(times) <= interval + 30))
            self.events[name] = times
            last, x = event["end"], end
            if name not in ("out", "return"):
                assert last - times[-1] >= 380
                i = self.index(last)
                # A gap can span a whole press. The preceding presentation
                # tells us nothing about the response to the new command,
                # even when its position and width happen to match.
                if name != "rest":  # The initial pose sends no input.
                    assert self.times[i] >= times[-1], ("No frame after command", name)
                assert abs(self.center[i]-x) <= 1, ("Wrong settled center", name, self.center[i])
                expected = 19 if name in ("rest", "release", "drop") else 26
                assert abs(self.width[i] - expected) <= 1, ("Stale settled width", name, self.width[i])
        # Look at the actual reversal, even if no frame landed on its exact apex.
        turn = self.events["back"][0]
        peak = self.center[(self.times >= turn-40) & (self.times <= turn+70)]
        assert len(peak) and peak.max() >= 20, "Missing reversal"

    def index(self, ms):
        i = np.searchsorted(self.times, ms, side="right") - 1
        assert np.all(i >= 0), "No frame available"
        return i

    def sample(self, name, center=False):
        times = self.events[name]
        # Never interpolate artwork. Sample the most recently presented frame.
        if len(times) == 1:
            points = times[0] + np.arange(0, 181, 10)
        else:
            points = np.linspace(times[0], times[-1], 20, endpoint=False)
            if name not in ("out", "return"):
                points = np.r_[points, times[-1] + np.arange(0, 381, 10)]
        return (self.center if center else self.width)[self.index(points)]


def score(runs, baseline=False):
    native, glass = runs
    assert native.os == glass.os
    errors, centers = {}, {}
    for name in list(PLAN)[1:]:
        left, right = native.sample(name), glass.sample(name)
        errors[name] = round(float(np.abs(left-right).mean()), 3)
        centers[name] = round(float(np.abs(native.sample(name, True) - glass.sample(name, True)).mean()), 3)
    result = dict(os=native.os, width_mae_pt=errors, center_mae_pt=centers, mean_pt=round(float(np.mean(list(errors.values()))), 3))
    for app, run in zip(("swiftui", "gpui"), runs):
        fast = run.sample("fast")
        peak, recoil = float(max(fast[:26])), float(min(fast[33:49]))
        result[app] = dict(frames=len(run.times), peak_pt=peak, recoil_pt=recoil,
                           final_pt=float(run.width[-1]), final_offset_pt=float(run.center[-1]))
        if not baseline:
            assert peak >= 27 and recoil <= 25, ("Missing stretch or recoil", app, peak, recoil)
            for name in ("lift", "relift", "release", "drop"):
                assert np.any((run.sample(name) > 20) & (run.sample(name) < 25)), (name, "snapped")
    if not baseline:
        assert result["mean_pt"] < 1 and max(errors.values()) < 2, errors
    return result


def clip(root, theme, runs):
    font = ImageFont.load_default(size=21)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "840x448", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "13",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(root/f"{theme}.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for phase, start, stop in [("lift", -120, 360), ("slow", 0, 800), ("fast", -30, 580),
                                   ("out", -40, 600), ("release", -40, 340),
                                   ("relift", -40, 340), ("return", -40, 520)]:
            for offset in np.arange(start, stop, 1000/120):
                sheet = Image.new("RGB", (840, 448), "#f8f9fa")
                draw = ImageDraw.Draw(sheet)
                for row, (run, label) in enumerate(zip(runs, ("SwiftUI", "GPUI"))):
                    i = run.index(run.events[phase][0] + offset)
                    y = 224 * row
                    draw.text((20, y+16), label, font=font, fill="#202321")
                    draw.text((820, y+16), f"{run.width[i]:.1f} pt", anchor="ra", font=font, fill="#202321")
                    sheet.paste(Image.fromarray(run.frames[i]).resize((800, 160), Image.Resampling.LANCZOS), (20, y+48))
                if phase == "fast" and 135 < offset < 143:
                    sheet.save(root/f"{theme}.png")
                writer.stdin.write(sheet.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    root = args.directory
    report = {}
    for theme in ("light", "dark"):
        def pair(folder):
            return [Recording(folder/theme/app, theme) for app in ("swiftui", "gpui")]
        before = score(pair(BASELINE), baseline=True)
        runs = pair(root)
        after = score(runs)
        assert after["mean_pt"] < before["mean_pt"] * .6
        report[theme] = dict(before=before, after=after)
        print(theme, "mean width error", before["mean_pt"], "→", after["mean_pt"], "pt")
        if args.video:
            clip(root, theme, runs)
    path = root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
