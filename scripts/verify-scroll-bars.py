#!/usr/bin/env python3
"""Check scroll positions, bar treatments and inspector geometry in rendered frames."""
import argparse
import json
from pathlib import Path

import numpy as np

from studio_capture import rgb

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "evidence/interaction/scroll-bars"
STEPS = [s.split(":")[0] for s in (ROOT / "ports/scroll_bars.steps").read_text().splitlines()]
PALETTE = np.array([(33, 126, 146), (216, 118, 57), (101, 87, 162),
                    (193, 78, 117), (50, 134, 99), (70, 102, 170)])
WIDTH = dict(inspect=200, drag=240, left=248, right=240, minimum=164, maximum=280,
             reopen=280, leading=280, **{"rtl-drag": 228})
TUNE = ("faint", "dense", "opaque", "transparent", "bounded", "bare", "fade", "reset")


def check_access(step, controls, width):
    rows = {c["name"]: c for c in controls}
    assert len(rows) == len(controls) and {"Details", "Top"} <= rows.keys(), (step, controls)
    assert ("Resize inspector" in rows) == bool(width), (step, controls)
    if width:
        rule = rows["Resize inspector"]
        assert rule["role"] == "separator" and abs(rule["width"] - width) < 1, (step, rule)
        assert (rule["minimum"], rule["maximum"], rule["step"]) == (164, 280, 8), rule
        assert rows["Glass strength"]["role"] == "slider" and rows["Opaque"]["role"] == "toggle button"
        if step in ("inspect", "faint", "dense", "reset"):
            expected = {"faint": .15, "dense": .85}.get(step, .5)
            allowance = .051 if step in ("faint", "dense") else .01
            assert abs(rows["Glass strength"]["value"] - expected) < allowance, (step, rows)
    else:
        assert not {"Done", "Glass strength", "Opaque"}.intersection(rows), (step, rows)
    target = None
    if step in ("inspect", "leading", "reopen"):
        target = "Done"
    elif step in WIDTH:
        target = "Resize inspector"
    elif step in ("dismiss", "done", "close"):
        target = "Details"
    if target:
        assert [c["name"] for c in controls if c["focused"]] == [target], (step, controls)


def check_run(folder, dark, linux=False, expected_scale=None, *, safe_area=False):
    conditions = folder / "conditions.json"
    mac = json.loads(conditions.read_text()) if conditions.exists() else None
    reduced = mac and mac["middle.png"]["reduceTransparency"]
    if (folder / "observations.json").exists():
        states = json.loads((folder / "observations.json").read_text())["states"]
        assert [row["state"] for row in states] == STEPS
        assert all(row["dpi"] == 96 and row["size"] == [720, 400] and row["windows"] == 1
                   for row in states), folder
    controls = {}
    if linux:
        history = json.loads((folder / "tree.json").read_text())
        controls = {h["step"]: h["controls"] for h in history}
        assert len(controls) == len(history)
    steps = STEPS.copy()
    if linux:
        steps[steps.index("drag"):steps.index("drag")] = TUNE
        steps.extend(("lazy-wheel", "lazy-return", "eager-start", "eager-wheel", "eager-return",
                      "eager-across-start", "eager-across-wheel", "eager-across-return"))
        assert list(controls) == steps, folder
    base = np.array([30]*3 if dark else [255]*3)
    panel = [37, 37, 40] if dark else [243, 243, 245]
    edges = {}
    widths = {}
    for step in steps:
        frame = rgb(folder / (step + ".png"))
        scale = frame.shape[1] / 720
        if mac:
            desc = mac[step + ".png"]
            assert desc["keyWindow"] and desc["applicationActive"] and desc["scale"] == scale
            assert desc["reduceTransparency"] == reduced and ("Dark" in desc["appearance"]) == dark
            # AppKit includes the title bar above the captured content.
            assert frame.shape[0] == 432 * scale, (folder, step, frame.shape)
            frame = frame[int(32*scale):]
        assert frame.shape[0] == 400 * scale and (not expected_scale or scale == expected_scale), folder

        def pixel(x, y):
            return frame[int(y*scale), int(x*scale)].astype(int)

        def expect(x, y, color):
            actual = pixel(x, y)
            assert abs(actual-color).max() <= 3, (folder, step, x, y, actual, color)

        width = 200 if step in TUNE else WIDTH.get(step, 0)
        rtl = step in ("leading", "rtl-drag")
        if linux:
            check_access(step, controls[step], width)
        # Count the flat panel at a height below every control. Also check
        # which edge owns it and the sample selected before the covered click.
        line = frame[int(324*scale)].astype(int)
        painted = (abs(line-panel).max(axis=1) <= 2).sum() / scale
        # Keyboard focus paints a three-point highlight inside the pane.
        if step in ("left", "right", "minimum", "maximum"):
            painted += 3
        assert abs(painted-width) <= 2, (folder, step, painted, width)
        if width:
            widths[step] = round(float(painted), 2)
            x = width/2 if rtl else 720-width/2
            expect(x, 324, panel)
            expect(x, 72, PALETTE[4])

        horizontal = step in ("horizontal", "across", "far", "back") or step.startswith("eager-across")
        # Derive the offset from the unobstructed viewport and each requested
        # anchor. Sample the entire unobstructed row/column away from text.
        if horizontal:
            first, stop, stride = 96, 624, 120
            offset = {"across": 16*120-204, "far": 48*120-528}.get(step, 0)
        else:
            first, stop, stride = 56, 356, 40
            offset = 16*40-130
            if step == "end":
                offset = 48*40-300
            elif step in ("start", "restored", "vertical") or step.startswith(("lazy-", "eager-")):
                offset = 0
            marker = width+22 if rtl else 21
            expect(marker, 28, [0, 204, 255])
            expect(marker, 378, [255, 149, 0])
        if step.endswith("-wheel"):
            offset = 69
        column = 438 if rtl else 150
        for pos in range(first+2, stop-1, 2):
            cell, within = divmod(pos-first+offset, stride)
            if 2 <= within <= stride-2:
                x, y = (pos, 70) if horizontal else (column, pos)
                color = PALETTE[cell % 6]
                if (safe_area and not horizontal and not reduced
                        and step not in ("hard", "solid", "hidden", "opaque", "bounded", "bare")):
                    # The soft SwiftUI treatment continues 10 pt past a
                    # pinned bar, including the first exposed row pixels.
                    center = pos + 0.5 / scale
                    top = 1 - center / 66 if offset > 0 else 0
                    bottom = 1 - (400 - center) / 54 if offset < 1620 else 0
                    strength = .15 if step == "faint" else (
                        .85 if step in ("dense", "transparent", "fade") else .5)
                    alpha = (.7 + .3 * strength) * max(0, top, bottom)
                    color = np.rint(color * (1-alpha) + base * alpha)
                expect(x, y, color)
        if horizontal:
            if offset == 0:
                expect(94, 70, base)
            elif step == "far":
                expect(626, 70, base)
        else:
            if offset == 0:
                expect(column, 54, base)
            elif step == "end":
                expect(column, 358, base)
            edges[step] = np.array([pixel(column, y) for y in (8, 48, 364, 392)])
    # All samples lie over the same four swatches. A transparent edge
    # preserves them. A soft edge fades more toward each outer boundary.
    bare = PALETTE[[5, 0, 2, 3]]
    assert abs(edges["hidden"]-bare).max() <= 3, folder
    assert abs(edges["middle"]-edges["soft"]).max() <= 2, folder
    fade = (abs(edges["soft"]-bare).sum(axis=1) / abs(base-bare).sum(axis=1))
    assert abs(edges["solid"]-edges["solid"][0]).max() <= 3, folder
    if reduced:
        for name in ("middle", "hard", "soft", "clear"):
            assert abs(edges[name]-bare).max() <= 3, (folder, name, edges[name])
    else:
        assert min(fade[0], fade[3]) > max(fade[1], fade[2]) + .25, (folder, fade)
        for region in (slice(0, 2), slice(2, 4)):
            hard = edges["hard"][region]
            for other in ("soft", "hidden", "solid"):
                assert abs(hard-edges[other][region]).max() > 8, (folder, other, region)
    if linux:
        for n in (0, 3):
            assert abs(edges["dense"][n]-base).sum()+10 < abs(edges["faint"][n]-base).sum(), folder
        for a, b in (("bare", "hidden"), ("dense", "transparent"), ("dense", "fade"),
                     ("inspect", "reset"), ("opaque", "solid")):
            assert abs(edges[a]-edges[b]).max() <= 3, (folder, a, b, edges[a], edges[b])
        assert abs(edges["bounded"]-edges["dense"]).max() > 8, folder
    print(folder, len(steps), "frames, outer fade", fade[[0, 3]].round(2), "drag widths",
          widths["drag"], widths["rtl-drag"])


def check_linux(root, *, safe_area=False):
    for s in ("1", "1.25", "1.5", "2"):
        check_run(root / "x11" / s, False, True, float(s), safe_area=safe_area)
    for theme in ("light", "dark"):
        for s in ("1", "2"):
            check_run(root / "wayland" / theme / s, theme == "dark", True, float(s), safe_area=safe_area)


def check_reference(folder, dark):
    rows = json.loads((folder / "frames.json").read_text())
    assert [r["step"] for r in rows] == ["start", "middle", "hard", "hidden", "soft", "end",
                                         "restored", "inspect", "dismiss"]
    offsets = {"middle": 510, "hard": 510, "hidden": 510, "soft": 510, "end": 1620}
    edges = {}
    for row in rows:
        name, frames, scale = row["step"], row["frames"], row["scale"]
        assert row["key"] and ("Dark" in row["appearance"]) == dark, row
        width = 520 if name == "inspect" else 720
        assert frames["viewport"] == [0, 0, width, 400], row
        assert frames["top"] == [0, 0, width, 56] and frames["bottom"] == [0, 356, width, 44], row
        if name == "inspect":
            assert frames["panel"] == [520, 0, 200, 400], row
        else:
            assert "panel" not in frames
        offset = offsets.get(name, 0)
        for cell in (0, 16, 47):
            assert frames[str(cell)] == [0, 56+40*cell-offset, width, 40], row
        image = rgb(folder / (name + ".png")).astype(int)
        assert image.shape == (400*scale, 720*scale, 3), (name, image.shape)
        # Standard transparency can extend the gradient 10 pt into the
        # viewport. Test that region against the color line between the
        # swatch and the backing. Everywhere else require the raw swatch.
        edges[name] = image[np.r_[0:56*scale, 356*scale:400*scale], 150*scale:210*scale]
        soft = not row["reduced"] and name != "hard"
        if name == "hidden" and soft:
            # Some systems retain the soft effect with a safeAreaBar. Only
            # accept it if both edges match the independent middle capture.
            soft = np.array_equal(edges[name], edges["middle"])
        for y in range(58, 355, 4):
            index, pos = divmod(y-56+offset, 40)
            if 2 <= pos <= 38:
                color = PALETTE[index % 6]
                delta = image[y*scale, 150*scale] - color
                center = y + .5 / scale
                top = 1 - center / 66 if offset > 0 else 0
                bottom = 1 - (400 - center) / 54 if offset < 1620 else 0
                alpha = .85 * max(0, top, bottom)
                if soft and alpha > 0:
                    direction = (30 if dark else 255) - color
                    measured = (delta @ direction) / (direction @ direction)
                    assert abs(measured-alpha) <= .02, (name, y, measured, alpha)
                    delta = delta - measured * direction
                assert abs(delta).max() <= 3, (name, y, delta)
    if all(row["reduced"] for row in rows):
        for style in ("middle", "soft", "hard"):
            assert np.array_equal(edges[style], edges["hidden"]), (folder, style)
    print(folder, len(rows), "SwiftUI frames, Reduce Transparency", rows[0]["reduced"])


def check_standard(theme):
    """Compare the same two edge strips on the active 2× Mac, away from text."""
    root = RECORD / "standard"
    native, desktop = root / "matched" / theme, root / "mac" / theme
    # Preserve the earlier explicitly styled reference as a negative control.
    conflict = root / "swiftui" / theme
    check_reference(conflict, theme == "dark")
    check_reference(native, theme == "dark")
    check_run(desktop, theme == "dark", expected_scale=2, safe_area=True)
    rows = json.loads((native / "frames.json").read_text())
    windows = json.loads((desktop / "conditions.json").read_text())
    assert all(r["scale"] == 2 and not r["reduced"] and not r["contrast"] for r in rows)
    assert all(w["os"] == rows[0]["os"] and not w["reduceTransparency"]
               and not w["increaseContrast"] for w in windows.values())
    # Include the extra 10 pt on both edges. Inspect and dismiss have
    # different scroll positions on the two hosts.
    strips = np.r_[0:132, 692:800]
    errors = {}
    for step in ("start", "middle", "hard", "hidden", "soft", "end", "restored"):
        ref = rgb(native / f"{step}.png")[strips, 300:420].astype(int)
        actual = rgb(desktop / f"{step}.png")[64 + strips, 300:420]
        errors[step] = round(float(abs(ref - actual).mean()), 3)
        assert errors[step] < 2, (theme, step, errors)
        if step == "hidden":
            previous = rgb(conflict / "hidden.png")[strips, 300:420]
            assert np.array_equal(previous, rgb(conflict / "soft.png")[strips, 300:420])
            assert abs(previous.astype(int) - ref).mean() > 30, theme
    print(theme, "edge mean error / 255", errors)


def check_before():
    # This regression selected Sample 16 when the pointer grabbed the divider
    # at y=180. Sample 17 must still be selected in all new captures.
    for port, scale, chrome in (("linux", 1.5, 0), ("mac", 1, 32), ("windows", 1, 0)):
        folder = RECORD / "before" / port
        for step, selected in (("inspect", 4), ("drag", 3)):
            image = rgb(folder / (step + ".png"))
            swatch = image[int((72+chrome)*scale), int(620*scale)]
            assert abs(swatch-PALETTE[selected]).max() <= 3, (folder, step, swatch)
    folder = RECORD / "before/mac"
    assert json.loads((folder / "conditions.json").read_text())["middle.png"]["reduceTransparency"]
    soft, bare = (rgb(folder / (name + ".png")).astype(int) for name in ("middle", "hidden"))
    assert abs(soft[40, 150]-bare[40, 150]).max() > 100


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--standard", action="store_true", help="Regrade the paired Retina recordings")
    mode.add_argument("--linux", type=Path)
    mode.add_argument("--desktop", type=Path)
    mode.add_argument("--swiftui", type=Path)
    args = parser.parse_args()
    if args.standard:
        for theme in ("light", "dark"):
            check_standard(theme)
    elif args.linux:
        check_linux(args.linux, safe_area=True)
    elif args.desktop:
        for theme in ("light", "dark"):
            check_run(args.desktop / theme, theme == "dark", safe_area=True)
    elif args.swiftui:
        for theme in ("light", "dark"):
            check_reference(args.swiftui / theme, theme == "dark")
    else:
        check_before()
        check_linux(RECORD / "linux")
        for theme in ("light", "dark"):
            check_standard(theme)
            check_reference(RECORD / "swiftui" / theme, theme == "dark")
            for port in ("mac", "windows"):
                check_run(RECORD / port / theme, theme == "dark")
