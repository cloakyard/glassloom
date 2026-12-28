#!/usr/bin/env python3
"""Compare row targeting, modal actions, focus and visible pixels against SwiftUI."""

import argparse
from hashlib import sha256
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/library-actions"
LINUX = ("x11-1", "x11-2", "wayland-1", "wayland-2")
STATES = (
    "selected",
    "other-alert",
    "other-cancel",
    "menu",
    "menu-cancel",
    "keyboard-menu",
    "keyboard-result",
    "alert",
    "alert-cancel",
    "reviewed",
    "confirmation",
    "outside",
    "confirmation-cancel",
    "confirmation-return",
    "removed",
    "navigate",
)
COMMANDS = ("Mark for review…", "Remove place…")


def panel_for(name, keyboard_opened):
    if name == "menu" or name == "keyboard-menu" and keyboard_opened:
        return "menu"
    if name in ("other-alert", "alert") or name == "keyboard-result" and keyboard_opened:
        return "alert"
    if name in ("confirmation", "outside", "confirmation-return"):
        return "confirmation"
    return "list"


def normalized(line):
    line = line.replace("...", "…").replace("•", "·")
    # Vision occasionally reads the final numeral 0 as a capital O in this 13 pt caption.
    if line in ("Reviews: 0 · Removed: O", "Reviews: 1 · Removed: O"):
        return line[:-1] + "0"
    return line


def shadow_profile(image, scale):
    """Measure neutral shadow darkening below the confirmation on a blank part of the detail."""

    def luma(x, y):
        return float(
            np.median(
                image[int(y * scale) : int((y + 1) * scale), int(x * scale) : int((x + 2) * scale)]
            )
        )

    ambient = luma(560, 270)
    return [round(ambient - luma(340, 269 + d), 2) for d in (2, 6, 12, 20, 32)]


def grade(path, engine, theme, *, require_pixels=False):
    raw = json.loads((path / "observations.json").read_text())
    states = raw["states"]
    assert [s["state"] for s in states] == list(STATES), (path, "incomplete replay")
    native = engine == "swiftui"
    linux = engine in LINUX
    if linux:
        assert raw["appearance"] == theme and raw["backend"] == engine.split("-")[0]
        assert "llvmpipe" in (path / "vulkan.txt").read_text()
    else:
        assert raw["os"] and isinstance(raw["keyboardUIMode"], int), (
            path,
            "keyboard navigation setting",
        )
    readback = path / "readback.json"
    ocr = json.loads(readback.read_text()) if readback.exists() else {}
    assert not require_pixels or ocr, (path, "missing independent text recognition")
    if ocr:
        assert set(ocr) == set(STATES)
    keyboard = next(s for s in states if s["state"] == "keyboard-menu")
    keyboard_opened = any(COMMANDS[0] in el["names"] for el in keyboard["elements"])
    assert native or keyboard_opened, (path, "Shift-F10 did not open commands")
    geometry, focus = {}, {}
    for step, s in enumerate(states):
        name = s["state"]
        panel = panel_for(name, keyboard_opened)
        selection = {"removed": "No selection", "navigate": "Lake"}.get(name, "Larch")
        removed = int(name in ("removed", "navigate"))
        reviewed = int(step >= STATES.index("reviewed"))
        status = f"Reviews: {reviewed} · Removed: {removed}"
        count = f"{4 - removed} places"
        expected = {"Selected: " + selection, count, status}
        controls = {
            "menu": COMMANDS,
            "list": (),
            "alert": ("Mark reviewed", "Cancel"),
            "confirmation": ("Cancel", "Remove"),
        }[panel]
        expected.update(controls)
        if panel == "alert":
            expected.add("Review Lagoon?" if name == "other-alert" else "Review Larch?")
        if panel == "confirmation":
            expected.add("Remove Larch?")
        nodes = s["elements"]
        labels = {n for e in nodes for n in e["names"]}
        assert expected <= labels, (path, name, "accessibility", expected - labels)
        unexpected = set((*COMMANDS, "Cancel", "Mark reviewed", "Remove")) - set(controls)
        assert not labels & unexpected, (path, name, "stale actions", labels & unexpected)
        file = path / (name + ".png")
        scale = s["scale"]
        assert scale == (int(engine[-1]) if linux else 2)
        width, height = s["size"]
        assert width == 680 and 399 <= height <= 401
        with Image.open(file) as image:
            assert image.size == (width * scale, height * scale)
            pixels = np.asarray(image.convert("L"))
        corner = int(pixels[330 * scale, 560 * scale])
        assert corner > 150 if theme == "light" else 12 < corner < 90, (file, corner)
        if ocr:
            assert ocr[name]["sha256"] == sha256(file.read_bytes()).hexdigest(), (
                file,
                "stale readback",
            )
            lines = {normalized(line) for line in ocr[name]["lines"]}
            if "detailLines" in ocr[name]:
                # Check the independently cropped count on each frame.
                # A dimmed 4 can read as 1 in the full window.
                detail = {normalized(line) for line in ocr[name]["detailLines"]}
                assert count in detail, (path, name, "detail count", detail)
                lines.update(detail)
            visible = expected - ({status} if panel in ("alert", "confirmation") else set())
            # Vision can join a sidebar label and a menu command on the same baseline.
            missing = {
                label
                for label in visible
                if not any(re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", line) for line in lines)
            }
            assert not missing, (path, name, "visible", missing, lines)
            assert not lines & unexpected, (path, name, "stale visible actions", lines & unexpected)
        role = (
            ("menu item" if linux else "AXMenuItem")
            if panel == "menu"
            else ("button" if linux else "AXButton")
        )
        rects = {}
        for control in controls:
            bounds = {
                tuple(el["rect"]) for el in nodes if el["role"] == role and control in el["names"]
            }
            assert len(bounds) == 1, (path, name, control, bounds)
            x, y, w, h = bounds.pop()
            assert 0 <= x < x + w <= width and 0 <= y < y + h <= height
            rects[control] = [x, y, w, h]
        if name in ("alert", "confirmation", "menu"):
            geometry[name] = rects
        if name in ("outside", "confirmation-return"):
            assert rects == geometry["confirmation"], (path, name, "dialog moved or closed")
        if name == "confirmation":
            shadow = shadow_profile(pixels, scale)
        focus[name] = s["focusedRole"]
        if linux:
            role_name, focused_label = {
                "menu": ("menu", "Larch"),
                "alert": ("alert", "Review Lagoon?" if name == "other-alert" else "Review Larch?"),
                "confirmation": ("dialog", "Remove Larch?"),
                "list": ("tree" if selection == "No selection" else "tree item", selection),
            }[panel]
            assert focus[name] == role_name, (path, name, "focus role", focus[name], role_name)
            if selection != "No selection":
                assert focused_label in s["focusedNames"], (path, name, "focus name", focused_label)
    return dict(
        states=len(states),
        independently_read_frames=len(ocr),
        controls_pt=geometry,
        focus_after_cancel=focus["confirmation-cancel"],
        focus_in_confirmation=focus["confirmation"],
        focus_in_menu=focus["menu"],
        focus_in_alert=focus["alert"],
        shift_f10_opens=keyboard_opened,
        reviews=reviewed,
        removals=removed,
        shadow_darkening=shadow,
    )


def compare(candidate, native):
    groups = []
    for state in ("alert", "confirmation"):
        for control, rect in candidate["controls_pt"][state].items():
            delta = np.array(rect) - native["controls_pt"][state][control]
            groups.append([*(delta[:2] + delta[2:] / 2), *delta[2:]])
    error = np.max(np.abs(groups), axis=0)
    assert error[:2].max() <= 1 and error[2:].max() <= 2, ("dialog buttons", error)
    return dict(
        max_center_error_pt=error[:2].tolist(),
        max_size_error_pt=error[2:].tolist(),
        shadow_mae=round(
            float(
                np.mean(np.abs(np.array(candidate["shadow_darkening"]) - native["shadow_darkening"]))
            ),
            2,
        ),
    )


def report(root, theme, recorded):
    if theme:
        native = json.loads((ARCHIVE / "results.json").read_text())[theme]["swiftui"]
        data = {key: grade(root / key, key, theme, require_pixels=recorded) for key in LINUX}
        for run in data.values():
            run["comparison"] = compare(run, native)
    else:
        data = {}
        for theme in ("light", "dark"):
            runs = {
                key: grade(root / theme / key, key, theme, require_pixels=recorded)
                for key in ("swiftui", "gpui")
            }
            runs["gpui"]["comparison"] = compare(runs["gpui"], runs["swiftui"])
            before = root / "before" / theme / "confirmation.png"
            if before.exists():
                with Image.open(before) as image:
                    old = shadow_profile(np.asarray(image.convert("L")), 2)
                runs["before"] = dict(
                    shadow_darkening=old,
                    shadow_mae=round(
                        float(np.mean(np.abs(np.array(old) - runs["swiftui"]["shadow_darkening"]))), 2
                    ),
                )
            data[theme] = runs
    output = root / "results.json"
    if recorded:
        assert json.loads(output.read_text()) == data, output
    else:
        output.write_text(json.dumps(data, indent=2) + "\n")
    print("Verified 16 library selection and dialog states per configuration in", root)


def report_settling(root, recorded):
    raw = json.loads((root / "settling.json").read_text())
    readback = json.loads((root / "settling-readback.json").read_text())
    assert raw["backend"] == "wayland" and raw["scale"] == 2
    states = raw["states"]
    report = {"appearance": raw["appearance"], "cpu_quota": raw["cpu_quota"], "samples": {}}
    for i, (action, expected) in enumerate((("reviewed", (1, 0)), ("removed", (1, 1)), ("navigate", (1, 1)))):
        samples = states[3*i:3*i+3]
        names = [s["state"] for s in samples]
        assert names == [action, action+"-1s", action+"-2s"]
        times = [s["elapsed_ms"] for s in samples]
        assert times == sorted(times) and all(actual >= target for actual, target in zip(times, (450, 1000, 2000)))
        rows = []
        for name, ms in zip(names, times):
            obs = readback[name]
            assert sha256((root / (name + ".png")).read_bytes()).hexdigest() == obs["sha256"]
            line, = [v for v in obs["lines"] if v.startswith("Reviews:")]
            match = re.fullmatch(r"Reviews: (\d+) [·•]?\s*Removed: (\d+)", normalized(line))
            assert match, (name, line)
            pair = tuple(map(int, match.groups()))
            rows.append({"ms": ms, "reviews": pair[0], "removed": pair[1], "matches": pair == expected})
        assert rows[-1]["matches"], (root, action, rows)
        report["samples"][action] = rows
    assert len(states) == 9 and len(readback) == 9
    output = root / "settling-results.json"
    if recorded:
        assert json.loads(output.read_text()) == report
    else:
        output.write_text(json.dumps(report, indent=2) + "\n")
    missed = [k for k,v in report["samples"].items() if not v[0]["matches"]]
    print("First receipt captures still stale:", missed, "· all three final samples matched in", root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--settling", action="store_true")
    args = parser.parse_args()
    if args.settling:
        report_settling(args.root, args.check_recorded)
    else:
        report(args.root, args.linux, args.check_recorded)
