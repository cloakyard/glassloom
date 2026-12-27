"""Check actual GPUI backdrop traffic, independent of the physical frame-time gate."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from frame_study import p95


def summarize(trace):
    assert trace["key"] and all(active for _, _, active in trace["updates"]), "Window lost focus"
    assert not trace["increase_contrast"]
    assert [i for i, _, _ in trace["updates"]] == list(range(1, 145))
    rows = [r for r in trace["drawables"] if -r["x"] / trace["scale"] > 24]
    # Inspect all submitted scenes after warmup, including repeat draws.
    assert rows and -rows[-1]["x"] == 144 * trace["scale"], "Missing last scene"
    assert all(r["completed"] for r in rows)
    shapes = {(r["width"], r["height"], r["lenses"], r["copies"], r["copied_pixels"]) for r in rows}
    assert len(shapes) == 1, shapes
    w, h, lenses, copies, pixels = shapes.pop()
    return dict(width=w, height=h, scale=trace["scale"], submissions=len(rows),
                reduce_transparency=trace["reduce_transparency"],
                idle=sum(r["encoded"] >= trace["end"] - 1000 for r in rows),
                lenses=lenses, copies=copies, copied_pixels=pixels,
                gpu_p95_ms=p95([r["gpu_ms"] for r in rows]))


def verify(root, binary):
    report = {}
    for mode in ("opaque", "independent", "shared", "renderer"):
        path = root / f"window-{mode}.json"
        confirmed = mode == "renderer"
        if binary:
            subprocess.run([binary, "--frame-study", path.resolve(), "1920", "24", mode, "60"],
                           env={**os.environ, "GLASS_FRAME_WHEEL": "0",
                                "GLASS_FRAME_PACING": "confirmed" if confirmed else "standard"},
                           check=True, timeout=45)
        trace = json.loads(path.read_text())
        if binary or any("drawable_wait_ms" in d for d in trace["drawables"]):
            assert all(d["confirmed_redraws"] == confirmed and 0 <= d["drawable_wait_ms"] <= d["encoded"]
                       for d in trace["drawables"]), "Pacing or drawable acquisition trace mismatch"
        report[mode] = summarize(trace)
        print(mode, report[mode], flush=True)
    assert len({(r["width"], r["height"], r["scale"], r["reduce_transparency"]) for r in report.values()}) == 1
    assert all(r["idle"] == 0 for r in report.values())
    def solid(row):
        assert row["lenses"] == row["copies"] == row["copied_pixels"] == 0

    solid(report["opaque"])
    separate, shared = report["independent"], report["shared"]
    renderer = report["renderer"]
    assert renderer["lenses"] == 24 and renderer["copies"] == 8
    model = json.loads((root / "batches.json").read_text())
    grid = model[f'{renderer["width"]}x{renderer["height"]}-24']
    assert renderer["copied_pixels"] == grid["copied_pixels"]
    if separate["reduce_transparency"]:
        solid(separate)
        solid(shared)
    else:
        assert shared["lenses"] == 3 and 0 < shared["copies"] <= 3 and shared["copied_pixels"] > 0
        # The renderer-only fixture requests continuous corners (spacing
        # -1), while GlassSurface paints an ordinary circle. A full-depth
        # circle can share more reads. Compare each to its own replay.
        circles = root / "circles.json"
        if binary or circles.exists():
            shape = json.loads(circles.read_text())[f'{separate["width"]}x{separate["height"]}-grid']
            assert shape["lenses"] == separate["lenses"] == 24
            assert shape["passes"] == separate["copies"]
            assert shape["pixels"] == separate["copied_pixels"]
        else:
            # Historical archives predate the circular scheduling path.
            for key in ("lenses", "copies", "copied_pixels"):
                assert separate[key] == renderer[key]
    dest = root / "window.json"
    if binary:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    else:
        assert json.loads(dest.read_text()) == report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--capture", type=Path, metavar="BINARY")
    args = parser.parse_args()
    verify(args.root, args.capture)
