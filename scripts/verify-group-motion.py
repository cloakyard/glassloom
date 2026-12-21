#!/usr/bin/env python3
"""Grade timestamped toolbar motion and make quarter-speed clips from real window frames."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from toolbar_metrics import bridge, face_mask, recorded_frames

WIDTH = 320
# Time since each command, with the interrupted merge and its reversal kept together.
PHASES = (("merge", 0, 500), ("separate", 1, 500), ("reverse", 2, 650))


def geometry(frame):
    # The horizontal bars of both symbols are 8 pt wide, centered in their respective tools.
    x = np.where(frame[62:66].min(axis=2) > 245)[1]
    left, right = x[x < 160], x[x >= 160]
    assert 48 <= len(left) <= 72 and 48 <= len(right) <= 72
    centers = (left.mean() + .5, right.mean() + .5)
    assert abs(sum(centers) - WIDTH) <= 2
    rgb = frame.astype(float)
    mask = face_mask(rgb, rgb[64, 8], 160, 64, round(centers[0]), 44, 2)
    return ((centers[1] - centers[0]) / 2 - 44, bridge(mask, 2))


class Recording:
    def __init__(self, directory, theme, reduced=None):
        info = json.loads((directory / "timeline.json").read_text())
        self.os = info["os"]
        assert info["key"] and info["scale"] == 2 and info["dark"] == (theme == "dark")
        assert not info["increaseContrast"] and not info["reduceTransparency"]
        assert info["reduceMotion"] == (reduced == "system")
        assert info.get("appReducedMotion", False) == (reduced == "app")
        if directory.name == "swiftui" and reduced:
            assert info["swiftUIReduceMotion"] == info["reduceMotion"]
        assert [e["gap"] for e in info["events"]] == [4, 32, 4, 32]
        self.events = np.array([e["ms"] for e in info["events"]])
        self.times = np.array(info["frames_ms"])
        assert self.times[0] < -70 and np.all(np.diff(self.times) > 0)
        assert 135 <= self.events[3] - self.events[2] <= 165
        self.images = recorded_frames(directory, len(self.times))
        self.values = np.array([geometry(frame) for frame in self.images])

    def indices(self, phase, offsets):
        # Hold each actual frame up to the next presentation, including idle intervals.
        return np.searchsorted(self.times, self.events[phase] + offsets, side="right") - 1

    def measure_reduced(self):
        gap, neck = self.values.T
        assert np.allclose(gap[0], 32, atol=.5)
        # Inspect every complete frame, including the brief second merge.
        assert np.all(np.minimum(abs(gap-4), abs(gap-32)) <= .5), "Unexpected travel"
        assert np.all(neck[gap < 16] >= 26) and np.all(neck[gap > 16] < 4)
        transitions = np.flatnonzero(np.diff(gap > 16)) + 1
        assert len(transitions) == 4 and np.allclose(gap[transitions], [4, 32, 4, 32], atol=.5)
        delays = self.times[transitions] - self.events
        assert np.all((delays >= 0) & (delays < 140)), delays
        return dict(frame_count=len(gap), presented_gaps_pt=gap[transitions].tolist(),
                    presentation_delay_ms=delays.round(1).tolist(), intermediate_frames=0)

    def measure(self):
        gap, neck = self.values.T
        report = {"frame_count": len(gap), "reverse_command_ms": round(float(self.events[3]-self.events[2]), 1)}
        for name, phase, duration in PHASES:
            elapsed = self.times - self.events[phase]
            moving = (elapsed >= 0) & (elapsed <= duration)
            assert moving.sum() >= 8, (name, "insufficient frames")
            samples = self.indices(phase, np.array([0, duration]))
            expected = [4, 32] if phase == 1 else [32, 4 if phase == 0 else 32]
            assert np.allclose(gap[samples], expected, atol=1), (name, gap[samples])
            if phase < 2:
                reached = neck >= 4 if phase == 0 else neck < 4
                when = elapsed[moving & reached][0]
                assert 45 < when < 230, (name, when)
                report[name + "_crossing_ms"] = round(float(when), 1)
            else:
                peak = neck[moving].max()
                assert 5 < peak < 27 and neck[samples[-1]] < 4, peak
                # A command can precede presentation of the in-flight join. Look for the
                # downward crossing after the peak, never the empty gap before the join.
                peak_at = self.times[moving & (neck == peak)][0]
                report["reverse_peak_bridge_pt"] = float(peak)
                report["reverse_min_gap_pt"] = round(float(gap[moving].min()), 2)
                after = moving & (self.times >= self.events[3]) & (self.times > peak_at) & (neck < 4)
                report["reverse_break_ms"] = round(float(self.times[after][0] - self.events[3]), 1)
        return report


def compare(native, gpui):
    assert native.os == gpui.os
    scores = {"swiftui": native.measure(), "gpui": gpui.measure()}
    for name, phase, duration in PHASES:
        offsets = np.arange(0, duration + 1, 1000 / 60)
        a, b = [rec.values[rec.indices(phase, offsets)] for rec in (native, gpui)]
        error = np.abs(a - b)
        gap, height = error.mean(axis=0)
        scores[name] = dict(gap_mae_pt=round(float(gap), 2), bridge_mae_pt=round(float(height), 2),
                            worst_gap_pt=round(float(error[:, 0].max()), 2),
                            worst_bridge_pt=float(error[:, 1].max()))
        assert gap < 2 and height < 4, (name, scores[name])
    return scores


def native_samples(root):
    """Read only the SwiftUI captures. The Web replay uses the same command clock as compare()."""
    rows = []
    for theme in ("light", "dark"):
        rec = Recording(root / theme / "swiftui", theme)
        for name, phase, duration in PHASES:
            offsets = np.arange(0, duration + 1, 1000 / 60)
            rows.append(dict(os=rec.os, theme=theme, phase=name, times=offsets.tolist(),
                             turn=rec.events[3] - rec.events[2] if name == "reverse" else None,
                             gaps=rec.values[rec.indices(phase, offsets), 0].tolist()))
    return rows


def movie(path, native, gpui):
    # 120 samples per second shown at 30 fps. Hold the end of each gesture briefly.
    font = ImageFont.load_default(size=18)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "640x244", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for name, phase, duration in PHASES:
            for t in np.arange(-70, duration + 100, 1000 / 120):
                sheet = Image.new("RGB", (640, 244), "#faf9f6")
                pen = ImageDraw.Draw(sheet)
                for i, (label, rec) in enumerate((("SwiftUI", native), ("GPUI", gpui))):
                    index = rec.indices(phase, t)
                    pen.text((i*320+160, 21), label, font=font, anchor="mm", fill="#202321")
                    sheet.paste(Image.fromarray(rec.images[index]), (i*320, 42))
                pen.text((320, 191), name.capitalize() + "   ·   Quarter speed", font=font,
                         anchor="mm", fill="#202321")
                if phase == 0 and 160 <= t < 168:
                    sheet.save(path.with_suffix(".png"))
                proc.stdin.write(sheet.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Could not encode the toolbar comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true", help="also export MP4s with FFmpeg")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--samples", action="store_true", help="print native motion samples for the Web replay")
    modes.add_argument("--reduced", dest="reduced", action="store_const", const="app")
    modes.add_argument("--system-reduced", dest="reduced", action="store_const", const="system")
    args = parser.parse_args()
    if args.samples:
        print(json.dumps(native_samples(args.root)))
        return
    report = {}
    for theme in ("light", "dark"):
        native, gpui = [Recording(args.root/theme/source, theme, args.reduced) for source in ("swiftui", "gpui")]
        if args.reduced:
            assert native.os == gpui.os
            report[theme] = dict(reduced_by=args.reduced, swiftui=native.measure_reduced(),
                                 gpui=gpui.measure_reduced())
        else:
            report[theme] = compare(native, gpui)
        print(theme, report[theme])
        if args.video:
            movie(args.root / theme, native, gpui)
    (args.root / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
