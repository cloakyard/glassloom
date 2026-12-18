"""Compare real client resizes and focus ownership with the SwiftUI toolbar."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/resize"
WIDTHS = [*range(552, 349, -1), *range(351, 553)]
HOST = [640, 360, 520, 640, 640, 520, 360, 640]


def reference(folder):
    check = runpy.run_path(str(Path(__file__).with_name("verify-toolbar-focus.py")))["native"]
    samples = []
    for theme in ("light", "dark"):
        path = folder / theme
        frames = json.loads((path / "resize.json").read_text())
        # AppKit also samples the turning point at the start of the return leg.
        assert frames[202]["inline"] == frames[203]["inline"] and frames[203]["width"] == 350
        assert len(frames) == 406
        assert all(row["active"] and row["shrinking"] == (i < 203) for i, row in enumerate(frames))
        frames.pop(203)
        assert [row["width"] for row in frames] == WIDTHS
        focus = check(path / "focus")
        assert all(row["keyboard_navigation"] for row in focus)
        samples.append((frames, focus))
    assert samples[0] == samples[1], "native themes disagree"
    return samples[0]


def replay(path, frames, host, before=False):
    lines = [line.split() for line in path.read_text().splitlines() if line.startswith("frame ")]
    expected = [(row["width"], name, name if name in row["inline"] else "More", row["inline"])
                for name in ("Next", "Share") for row in frames]
    if not before:
        for width, row in zip(HOST, host, strict=True):
            focus = "Window" if row["role"] == "AXWindow" else row["focus"]
            expected.append((width, "Host", focus, row["inline"]))
    assert len(lines) == len(expected), (path, len(lines))
    visibility = focus = 0
    for i, (line, (width, target, owner, labels)) in enumerate(zip(lines, expected)):
        assert line[1:4] == [str(i), str(width), target], (path, i, line)
        actual = [part.split("=")[0] for part in line[5:]]
        centers = [float(part.split("=")[1]) for part in line[5:]]
        assert all(18 <= x <= width - 18 for x in centers), line
        assert all(b - a >= 36 for a, b in zip(centers, centers[1:])), line
        visibility += actual != labels
        focus += line[4] != owner
        if not before:
            assert actual == labels and line[4] == owner, (path, line, labels, owner)
    return dict(samples=len(lines), inline_mismatches=visibility, focus_route_mismatches=focus)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", nargs=2, type=Path, metavar=("EXAMPLE", "OUT"))
    parser.add_argument("--native", type=Path, default=ROOT / "swiftui")
    parser.add_argument("--record", action="store_true")
    for platform in ("mac", "windows", "linux"):
        parser.add_argument("--" + platform, type=Path)
    args = parser.parse_args()
    if args.capture:
        binary, out = args.capture
        out.mkdir(exist_ok=True, parents=True)
        with (out / "resize.log").open("wb") as log:
            subprocess.run([binary.resolve(), "--resize-study"], stdout=log, check=True, timeout=160)
        return
    frames, host = reference(args.native)
    changes = [row for i, row in enumerate(frames) if i == 0 or row["inline"] != frames[i-1]["inline"]]
    results = dict(transitions=changes, window_focus=host)
    paths = {key: getattr(args, key) for key in ("mac", "windows", "linux") if getattr(args, key)}
    for key, folder in (paths or {k: ROOT / k for k in ("mac", "windows", "linux")}).items():
        runs = ("x11", "wayland") if key == "linux" else ("",)
        for run in runs:
            name = f"{key}/{run}" if run else key
            results[name] = replay(folder / run / "resize.log", frames, host)
            print(name, results[name])
    if not paths:
        results["before"] = replay(ROOT / "before/resize.log", frames, host, before=True)
        summary = ROOT / "results.json"
        if args.record:
            summary.write_text(json.dumps(results, indent=2) + "\n")
        else:
            assert results == json.loads(summary.read_text()), summary


if __name__ == "__main__":
    main()
