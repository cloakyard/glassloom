"""Compare smooth tracking to direct edits with and without an extra host frame request."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

tracking = runpy.run_path(str(Path(__file__).with_name("verify-slider-tracking.py")))
MODES = ("normal", "layer", "smooth", "smooth-double")


def intermediate(run, mode, *, legacy=False):
    # Inspect actual recorded frames. Ignore fractional motion up to 0.75 pt
    # from a commanded position to allow for rim and rasterization changes.
    frames = {}
    for name, (origin, step) in tracking["LEGS"].items():
        t = run.events[name]
        center = run.center[(run.times >= t[0]) & (run.times < t[-1])]
        distance = center - origin
        residual = np.abs(distance - step * np.rint(distance / step))
        count = int(np.count_nonzero(residual > .75))
        if not tracking["expects_interpolation"](mode, legacy):
            assert count == 0, ("Unexpected smoothing", mode, name, count)
        else:
            assert count >= 2, ("Missing intermediate motion", mode, name, count)
        frames[name] = dict(intermediate=count, total=len(center))
    return dict(frames_in_motion=frames)


def verify(root, *, recorded=None):
    # Smoothing on two drawables predates the capture of the Metal layer's
    # actual drawable count. Require both checks on every new study.
    legacy = recorded is not None and "double_buffer_tracking" not in recorded
    depth = recorded is None or "drawable_limits" in recorded
    report = tracking["matrix"](root, MODES, lambda run, mode: intermediate(run, mode, legacy=legacy),
                                ordered_double=depth)
    if not legacy:
        report["double_buffer_tracking"] = "smooth"
    if depth:
        report["drawable_limits"] = {mode: tracking["drawable_limit"](mode) for mode in MODES}
    for mode, summary in report["summary"].items():
        frames = [f for run in report["runs"].values() for f in run[mode]["frames_in_motion"].values()]
        summary["intermediate"] = sum(f["intermediate"] for f in frames)
        summary["total"] = sum(f["total"] for f in frames)
    return report


def pack(source, dest, report):
    """Keep every sampled pixel, the event clock and the independent final still."""
    for order in ("first", "reverse"):
        for theme in ("light", "dark"):
            for mode in ("swiftui", *MODES):
                path = Path(order)/theme/mode
                run, _ = tracking["checked"](source/path, theme, mode, ordered_double="drawable_limits" in report)
                folder = dest/path
                folder.mkdir(parents=True, exist_ok=True)
                for name in ("timeline.json", "settled.png"):
                    shutil.copyfile(source/path/name, folder/name)
                Image.fromarray(run.rows).save(folder/"sections.png")
    assert verify(dest, recorded=report) == report
    (dest/"results.json").write_text(json.dumps(report, indent=2)+"\n")


def clip(root, theme):
    # Play the first trial continuously through the turn. Use the latest real
    # frame at each timestamp, including duplicates, with no motion synthesis.
    folder = root/"first"/theme
    runs = [(tracking["checked"](folder/mode, theme, mode)[0], label)
            for mode, label in [("swiftui", "SwiftUI"), ("layer", "Direct tracking"),
                                ("smooth", "Smooth tracking")]]
    if any(run.frames is None for run, _ in runs):
        raise ValueError("Video requires full captures. Use review-slider-motion.py for the measured rows.")
    font = ImageFont.load_default(size=26)
    bg, ink = ("#f8f9fa", "#202321") if theme == "light" else ("#18191a", "#f7f8fa")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "848x684", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "13",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(root/f"{theme}.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for frame in range(360):
            sheet = Image.new("RGB", (848, 684), bg)
            draw = ImageDraw.Draw(sheet)
            for row, (run, label) in enumerate(runs):
                i = run.index(run.events["fast"][0] - 50 + frame * 1000/240)
                y = row * 222
                draw.text((24, y+16), label, font=font, fill=ink)
                draw.text((824, y+16), f"{run.center[i]:+.1f} pt", anchor="ra", font=font, fill=ink)
                crop = Image.fromarray(run.frames[i]).resize((800, 160), Image.Resampling.LANCZOS)
                sheet.paste(crop, (24, y+56))
            if frame == 40:
                sheet.save(root/f"{theme}.png")
            writer.stdin.write(sheet.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--pack", type=Path, help="Write a regradable archive of the measured rows and final stills")
    parser.add_argument("--rows", action="store_true", help="Grade raw captures in a new rows/ archive without encoding full frames")
    args = parser.parse_args()
    if args.rows:
        if args.check_recorded or args.video or args.pack:
            parser.error("--rows requires a fresh capture and a separate output")
        args.directory = tracking["motion"]["pack_rows"](args.directory, MODES)
    path = args.directory/"results.json"
    recorded = json.loads(path.read_text()) if args.check_recorded else None
    report = verify(args.directory, recorded=recorded)
    if args.check_recorded:
        assert recorded == report
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    if args.pack:
        pack(args.directory, args.pack, report)
    for mode, row in report["summary"].items():
        print(mode, row)
    if args.video:
        for theme in ("light", "dark"):
            clip(args.directory, theme)
