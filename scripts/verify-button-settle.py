#!/usr/bin/env python3
"""Check the last input, evaluated view, streamed pixels and independent still separately."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from button_scroll_metrics import X, Y, mae, masks, positions_for, reference, still
from toolbar_metrics import recorded_frames

APPS = {"swiftui": "swiftui", "gpui": "default", "layer": "layer"}


def snapshots(path, names, display):
    # One lossless strip per run, with stream crops followed by stills.
    streams = names + (["display"] if display else [])
    screenshots = [n for n in names if not n.startswith("redraw-")] + ["stopped"]
    if display:
        screenshots.append("display")
    atlas = path/"samples.png"
    if (path/"initial.bgra").exists():
        pixels = [np.fromfile(path/(n+".bgra"), np.uint8).reshape(80, 224, 4)[:, :, 2::-1]
                  for n in streams]
        pixels.extend(still(path/(n+".png"))[:, :, :3] for n in screenshots)
        Image.fromarray(np.vstack(pixels).astype(np.uint8)).save(atlas)
    with Image.open(atlas) as image:
        assert image.size == (224, 80*(len(streams)+len(screenshots))) and image.mode == "RGB"
        tiles = np.asarray(image, dtype=np.int16).reshape(-1, 80, 224, 3)
    return dict(zip(streams, tiles[:len(streams)], strict=True)), dict(zip(screenshots, tiles[len(streams):], strict=True))


def verify(path, theme, app, expected, face):
    data = json.loads((path/"timeline.json").read_text())
    assert data["key"] and data["scale"] == 2 and data["dark"] == (theme == "dark")
    assert data["schedule"] == APPS[app] and data["actions"] == 0 and data["focus"] == -1
    assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"))
    stripes = path.name == "stripes"
    offsets = list(range(1, 385)) if stripes else (list(range(1, 9)) + list(range(7, -1, -1))) * 12
    events = data["events"]
    assert [e["offset"] for e in events] == offsets
    assert [e["offset"] for e in data["receipts"]] == offsets
    assert all(e["kind"] == 2 and e["step"] == i and e["ms"] >= events[i-1]["ms"]
               for i, e in enumerate(data["receipts"], 1))
    if app == "layer":
        assert all(e["layer_us"] >= 0 for e in data["receipts"])
    views = data["views"]
    assert all(1 <= v["step"] <= len(offsets) and v["offset"] == offsets[v["step"]-1] for v in views)
    assert np.all(np.diff([v["step"] for v in views]) > 0)
    if not stripes:
        # A return to zero is meaningful only after the view actually moved.
        for start in range(0, len(offsets), 16):
            assert any(start < v["step"] < start+16 and v["offset"] > 0 for v in views), (path, start)
    samples = data["samples"]
    names = ["initial"] + (["rest-80", "rest-300", "rest-1000", "fresh", "redraw"] if stripes else
                           [f"{phase}-{i}" for i in range(12) for phase in ("rest", "redraw")])
    assert [s["name"] for s in samples] == names
    assert np.all(np.diff([e["ms"] for e in events]) > 0)
    assert np.all(np.diff([s["ms"] for s in samples]) > 0)
    images, stills = snapshots(path, names, data.get("display", False))
    positions, _ = positions_for(np.stack([*images.values(), *stills.values()]), expected, path)
    stream_positions = dict(zip(images, positions[:len(images)].tolist(), strict=True))
    still_positions = dict(zip(stills, positions[len(images):].tolist(), strict=True))
    misses, results = [], {}
    stopped = stills["stopped"]
    if still_positions["stopped"] != offsets[-1]:
        misses.append("stopped offset")
    display = None
    if "display" in images:
        assert stripes
        display = dict(stream=stream_positions["display"], still=still_positions["display"],
                       face_mae=mae((images["display"]-stills["display"])[face]),
                       stream_vs_window=mae((images["display"]-images["redraw"])[face]),
                       still_vs_window=mae((stills["display"]-stills["redraw"])[face]))
        if display["stream"] != 384 or display["still"] != 384:
            misses.append("display offset")
        if display["face_mae"] >= 3:
            misses.append("display face")
    for i, sample in enumerate(samples):
        name = sample["name"]
        step = 0 if not i else (384 if stripes else 16*((i+1)//2))
        assert sample["step"] == step and sample["count"] > 0
        if step:
            last = next(v for v in reversed(views) if v["ms"] <= sample["ms"])
            assert last["offset"] == sample["view"] and last["step"] <= step
            if last["step"] != step:
                misses.append(name+" final view")
        target = offsets[step-1] if step else 0
        row = dict(stream=stream_positions[name], view=sample["view"], still=still_positions.get(name))
        if step:
            row["idle_ms"] = round(sample["ms"]-events[step-1]["ms"], 1)
            row["frame_after_input_ms"] = round(sample["frame_ms"]-events[step-1]["ms"], 1)
            if name.startswith("rest"):
                assert row["idle_ms"] >= (int(name.split("-")[1]) if stripes else 300) - 1
        if stream_positions[name] != target or still_positions.get(name, target) != target or (step and row["view"] != target):
            misses.append(name+" offset")
        if name in stills:
            diff = images[name]-stills[name]
            row["face_mae"] = mae(diff[face])
            row["face_bias"] = round(float(diff[face].mean()), 3)
            row["exposed_mae"] = mae(diff[(abs(Y) >= 34) | (abs(X) > 105)])
            if row["face_mae"] >= 3:
                misses.append(name+" face")
        if stripes and step:
            row["stream_vs_stopped"] = mae((images[name]-stopped)[face])
            row["still_vs_stopped"] = mae((stills[name]-stopped)[face])
        results[name] = row
    return dict(os=data["os"], samples=results, outside=misses, stopped=still_positions["stopped"], display=display)


def check_known_failure(expected):
    # A passing rerun must not erase the original one-point failure.
    path = Path(__file__).resolve().parents[1]/"evidence/interaction/button/scroll/stripes/stale-layer/brick"
    data = json.loads((path/"timeline.json").read_text())
    last = recorded_frames(path, len(data["frames_ms"]), compact=True, dimensions=(224, 80))[-1]
    assert data["views"][-1]["offset"] == data["receipts"][-1]["offset"] == 0
    assert positions_for(np.stack([last, still(path/"return.png")]), expected, path)[0].tolist() == [1, 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    charts = {photo: reference(photo) for photo in ("brick", "stripes")}
    check_known_failure(charts["brick"])
    result = {}
    for theme in ("light", "dark"):
        face = (abs(X) < 72) & (abs(Y) < 21)
        for app in APPS:
            face &= masks(args.root/theme/app, theme)[1]
        assert face.sum() > 2500
        for app in APPS:
            for photo, expected in charts.items():
                path = args.root/theme/app/photo
                result[f"{theme}/{app}/{photo}"] = verify(path, theme, app, expected, face)
    assert len({v["os"] for v in result.values()}) == 1
    output = args.root/"results.json"
    misses = {k: v["outside"] for k, v in result.items() if v["outside"]}
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, output
        print("Reproduced settling measurements and historical failure. Recorded misses", misses)
    else:
        output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
        if misses:
            raise SystemExit(f"Outside settling limits {misses}. Measurements saved in {args.root}")
        print("Settling checks passed", args.root)


if __name__ == "__main__":
    main()
