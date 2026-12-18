"""Compare live toolbar admission, painted icon centers and dispatch with SwiftUI."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar"
WIDTHS = [640, 560, 540, 520, 440, 400, 360, 320, 280, 240, 200, 640]
STEPS = ["wide", *[f"at{w}" for w in WIDTHS[1:-1]], "restored"]
THEMES = ("light", "dark")
ACTIONS = ["Add", "Share", "Previous", "Next", "Pin", "Share", "Add"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def pixels(path, scale, dark, native=False):
    with Image.open(path) as image:
        gray = np.asarray(image.convert("L"))
    # GPUI's Mac capture includes the titlebar above the client area.
    y = 0 if native else max(0, gray.shape[0] - round(280 * scale))
    gray = gray[y:]
    assert gray.shape[0] >= 210 * scale and (gray[round(90 * scale), 6] < 128) == dark, path
    return gray


def centers(frame, scale, dark, targets=None):
    # Ignore the title and traffic lights in SwiftUI. On GPUI, measure only
    # the central 22 pt of each action to exclude the rim and focus ring.
    strip = frame[round(15 * scale):round(37 * scale)]
    mask = strip > 68 if dark else strip < 200
    ink = np.flatnonzero(mask.any(axis=0))
    if targets is None:
        ink = ink[(ink > 160 * scale) & (ink < frame.shape[1] - 3 * scale)]
        # A newly resized native toolbar may have painted only the empty
        # glass capsules. Report zero centers so the caller can check the
        # required count for the phase it recorded.
        if not ink.size:
            return []
        runs = np.split(ink, np.flatnonzero(np.diff(ink) > 6 * scale) + 1)
    else:
        runs = [ink[abs(ink + .5 - x * scale) <= 11 * scale] for x in targets]
    assert all(len(run) >= 5 * scale for run in runs), runs
    return [round(float(run[0] + run[-1] + 1) / (2 * scale), 2) for run in runs]


def native(folder, dark):
    frames = read(folder / "toolbar.json")
    menus = read(folder / "menus.json")
    assert [frame["width"] for frame in frames] == WIDTHS
    assert [frame["actions"] for frame in frames] == [
        [] if i < 3 else ACTIONS[:1] if i < 6 else ACTIONS[:2] if i < 11 else ACTIONS
        for i in range(len(WIDTHS))]
    result = []
    for i, row in enumerate(frames):
        assert row["active"] and ("Dark" in row["appearance"]) == dark
        scale = row["scale"]
        frame = pixels(folder / f"frame-{i}.png", scale, dark, native=True)
        assert frame.shape[1] == row["width"] * scale
        labels, hidden = [], []
        for item in row["items"]:
            if item["id"] in ("NSToolbarSpaceItem", "NSToolbarFlexibleSpaceItem"):
                continue
            children = [action[0] for action in item.get("members", [])]
            if item["visible"]:
                labels.extend(children or [item["label"]])
            else:
                hidden.append(dict(label=" / ".join(children) or item["label"],
                                   children=children, enabled=True))
        if hidden:
            labels.append("More")
            assert hidden == menus[0 if i < 6 else 1], (hidden, menus)
        x = centers(frame, scale, dark)
        assert len(x) == len(labels), (folder, i, x, labels)
        result.append(dict(width=row["width"], icons=dict(zip(labels, x))))
    return dict(appearance=row["appearance"], reduce_motion=row["reduceMotion"],
                reduce_transparency=row["reduceTransparency"], scale=scale,
                actions=row["actions"], menus=menus, frames=result)


def replay(folder, dark, reference, expected_scale=None):
    lines = [line.split() for line in (folder / "app.log").read_text(errors="replace").splitlines()]
    actions = [(int(line[1]), line[2]) for line in lines if line[:1] == ["action"]]
    assert actions == list(zip([520, 360] + [640] * 5, reference["actions"])), (folder, actions)
    assert [int(line[1]) for line in lines if line[:1] == ["width"]] == WIDTHS[1:], folder
    with Image.open(folder / "wide.png") as wide:
        # Xvfb reserves one point on each 1280 px screen at 2x.
        scale = expected_scale or wide.width / 640
        assert abs(wide.width - 640 * scale) <= 2 and wide.height >= 280 * scale, folder
    frames = []
    for step, native_frame in zip(STEPS, reference["frames"]):
        width, icons = native_frame["width"], native_frame["icons"]
        # Icon canvases report actual paint bounds, never planned layout slots.
        painted = {}
        for line in lines:
            if line[:2] == ["icon", str(width)]:
                _, _, label, x, y = line
                assert abs(float(y) - 26) <= 1, line
                painted[label] = float(x)
        assert list(painted) == [label for label in icons if label != "More"], (folder, width, painted)
        if "More" in icons:
            painted["More"] = width - 26
        frame = pixels(folder / f"{step}.png", scale, dark)
        x = centers(frame, scale, dark, painted.values())
        delta = max(abs(a-b) for a, b in zip(icons.values(), x))
        assert delta <= 3, (folder, width, icons, x)
        frames.append(dict(width=width, icons=dict(zip(icons, x)), max_delta_pt=round(delta, 2)))
    # When every action collapses the reported inline set is empty. Check
    # the menu actually appeared and left the area below the bar on Escape.
    area = np.s_[round(56*scale):round(102*scale), round(170*scale):round(300*scale)]
    changes = [pixels(folder / f"{name}.png", scale, dark)[area] for name in ("at200", "compact", "cancel")]
    before, opened, after = (image.astype(int) for image in changes)
    changed = [int((abs(image - before) > 30).sum()) for image in (opened, after)]
    assert changed[0] > 150 * scale**2 and changed[1] <= 10 * scale**2, (folder, changed)
    # Compare every transition in the callback's status area. Disabled
    # Copy must leave Pin intact. A frame lag at Pin can otherwise look
    # like a spurious Copy action in the following capture.
    status = np.s_[round(91*scale):round(138*scale), round(250*scale):round(390*scale)]
    previous = None
    for name in ("previous", "next", "pin", "copy", "share", "add"):
        frame = pixels(folder / f"press-{name}.png", scale, dark)[status]
        if previous is not None:
            delta = np.count_nonzero(frame != previous)
            assert (delta == 0 if name == "copy" else delta >= 15 * scale**2), (folder, name, delta)
        early = folder / f"press-{name}-early.png"
        if early.exists() and not np.array_equal(frame, pixels(early, scale, dark)[status]):
            print("Early status differs from the settled frame", early)
        previous = frame
    return dict(scale=scale, actions=actions, compact_menu_changed_pixels=changed,
                max_delta_pt=max(row["max_delta_pt"] for row in frames), frames=frames)


def verify(platform, path, refs):
    if platform == "linux":
        cases = [(f"x11/{s}", "light", s) for s in (1, 1.25, 1.5, 2)]
        cases += [(f"wayland/{t}/{s}", t, s) for t in THEMES for s in (1, 2)]
    else:
        cases = [(t, t, None) for t in THEMES]
    results = {key: replay(path / key, theme == "dark", refs[theme], scale)
               for key, theme, scale in cases}
    print(platform, len(cases), "replays, maximum horizontal icon difference",
          max(r["max_delta_pt"] for r in results.values()), "pt")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=ROOT / "swiftui")
    parser.add_argument("--record", action="store_true", help="write summaries in the evidence directory")
    for key in ("mac", "linux", "windows"):
        parser.add_argument("--" + key, type=Path)
    args = parser.parse_args()
    refs = {t: native(args.native / t, t == "dark") for t in THEMES}
    targets = {k: v for k, v in vars(args).items() if k in ("mac", "linux", "windows") and v}
    if not targets:
        targets = {p: ROOT / p for p in ("mac", "linux", "windows")}
    results = {"swiftui": refs}
    for platform, path in targets.items():
        results[platform] = verify(platform, path, refs)
    for platform, data in results.items():
        dest = ROOT / platform / "results.json"
        if args.record:
            dest.write_text(json.dumps(data, indent=2) + "\n")
        elif args.native == ROOT / "swiftui" and targets.get(platform, ROOT / platform) == ROOT / platform:
            assert read(dest) == json.loads(json.dumps(data)), f"Stale summary {dest}"


if __name__ == "__main__":
    main()
