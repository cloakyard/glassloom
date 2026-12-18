#!/usr/bin/env python3
"""Grade Dispatch using visible actions, message order, sheet geometry and AT-SPI focus."""
from functools import partial

import numpy as np

from studio_capture import ROOT, changes_at, read_rows, rgb, run, step_list

ARCHIVE = ROOT / "evidence/interaction/dispatch"
STEPS = step_list("dispatch")
until = partial(changes_at, STEPS)
COVER = {"reader", "backfocus", "backcycle", "reopen"}
PANEL = set(STEPS[STEPS.index("show"):STEPS.index("dismiss")]) | {"pointer", "frosted"}
FIRST = "Ferries to the outer islands"
SECOND = "A field guide to tide pools"


def check_access(row):
    step, nodes = row["state"], row["controls"]
    assert not row["assisted"]
    focus = until(step, ("start", FIRST), ("archived", SECOND), ("show", "Trip details"),
                  ("next", "Read full"), ("closefocus", "Close"), ("cycle", "Trip details"),
                  ("previous", "Close"), ("readfocus", "Read full"), ("reader", "Trip reader"),
                  ("backfocus", "Back"), ("back", "Read full"), ("reopen", "Trip reader"),
                  ("return", "Read full"), ("dismiss", SECOND), ("pointer", "Trip details"),
                  ("backdrop", SECOND), ("frosted", "Trip details"), ("closed", SECOND), ("reset", FIRST))
    actual = [n["name"] for n in nodes if n["focused"]]
    assert actual == [focus], (step, actual, focus)
    expected = ["Reset"]
    if step in ("pinopen", "leading"):
        expected.append("Pin" if step == "pinopen" else "Unpin")
    if step in ("trailing", "more", "rtlopen"):
        expected += ["Archive", "Later"]
    if step in PANEL:
        expected += ["Trip details", "Read full", "Close"]
    if step in COVER:
        expected += ["Trip reader", "Back"]
    controls = [n["name"] for n in nodes if n["role"] in ("dialog", "button", "push button")]
    assert controls == expected, (step, controls, expected)
    toggles = until(step, ("start", []), ("mirror", ["Mirror"]), ("clear", []),
                    ("frost", ["Frost"]), ("reset", []))
    assert [n["name"] for n in nodes if n.get("checked")] == toggles, step
    return focus


def crop(frame, scale, box):
    x, y, right, bottom = (i*scale for i in box)
    return frame[y:bottom, x:right]


def color_mask(region, color):
    return abs(region.astype(np.int16) - np.array(color, dtype=np.int16)).max(2) < 6


def measure_actions(frames, scale):
    pin, archive, later = [23, 100, 88], [177, 61, 64], [115, 78, 145]
    measurements = {}
    for step, tint, left, right in [
        ("pinpull", pin, 28, 98), ("pinopen", pin, 28, 116),
        ("leading", pin, 28, 116), ("trailing", archive, 588, 676),
        ("trailing", later, 500, 588), ("armed", archive, 192, 676),
        ("reverse", archive, 660, 676), ("pullout", archive, 184, 676),
        ("full", archive, 174, 676), ("rtlpull", archive, 28, 116),
        ("rtlopen", archive, 28, 116), ("rtlopen", later, 116, 204),
    ]:
        # A wide strip of solid color distinguishes the action from a badge.
        band = crop(frames[step], scale, (0, 130, 704, 176))
        columns = np.flatnonzero(color_mask(band, tint).sum(0) > 27*scale)
        assert columns.size > (right-left)*scale*0.75, (step, columns.size)
        edges = [int(columns[0])/scale, int(columns[-1]+1)/scale]
        assert abs(edges[0]-left) <= 3 and abs(edges[1]-right) <= 3, (step, edges)
        measurements.setdefault(step, []).append(edges)

    # The first pilot rendered dark text on both dark action fills.
    for start in (510, 598):
        label = crop(frames["trailing"], scale, (start, 139, start+66, 167))
        assert (label.min(2) > 192).sum() > 18*scale**2, (start, "action label contrast")
    for step, color in [("pinned", pin), ("later", later), ("rtllater", later)]:
        badge = crop(frames[step], scale, (582, 140, 658, 166))
        assert color_mask(badge, color).sum() > 950*scale**2, (step, "badge")
    for step in ("start", "unpin", "revert", "reject", "outside", "archived", "dismiss", "reset"):
        # Check every sender, including the empty slot after removing Mira.
        expected = [[21, 85, 123], [1, 108, 96], [153, 64, 65], [84, 63, 133]]
        if step in ("archived", "dismiss"):
            expected = expected[1:]
            slot = crop(frames[step], scale, (46, 369, 86, 405))
            assert color_mask(slot, expected[-1]).sum() < 5*scale**2
        for i, color in enumerate(expected):
            y = 153 + i*78
            badge = crop(frames[step], scale, (46, y-20, 86, y+20))
            assert color_mask(badge, color).sum() > 800*scale**2, (step, i)
    return measurements


def measure_panels(frames, scale, mac):
    heights = {}
    for step, frame in frames.items():
        corner = frame[20*scale, 4*scale].astype(int)
        if step in COVER:
            sun = crop(frame, scale, (550, 80, 626, 164))
            assert color_mask(sun, [255, 221, 148]).sum() > 5200*scale**2, step
            assert abs(corner-[1, 108, 96]).max() < 5, (step, corner)
        elif step in PANEL:
            assert abs(corner-[155, 160, 168]).max() < 6, (step, corner)
            top = until(step, ("show", 336), ("middle", 162), ("small", 336),
                        ("lift", 136), ("snap", 162), ("raise", 56), ("lower", 210),
                        ("interrupt", 56), ("shrink", 162), ("pointer", 336))
            # The grip loses its blue fill when a child owns focus. Then
            # independently locate the first numbered stop in the content.
            grip = crop(frame, scale, (329, 0, 375, 512))
            y, _ = np.where(color_mask(grip, [24, 126, 250]))
            focused = step not in ("next", "closefocus", "previous", "readfocus", "back", "return")
            assert (len(y) > 90*scale**2) == focused, (step, len(y))
            if focused:
                measured = (float(np.median(y))+0.5)/scale-14
                assert abs(measured-top) <= 2, (step, measured, top)
            if step != "scroll":
                dots = crop(frame, scale, (35, 0, 47, 512))
                blue, _ = np.where(color_mask(dots, [19, 86, 116]))
                assert len(blue) > 120*scale**2, (step, len(blue))
                first = int(blue.min())/scale-83
                assert abs(first-top) <= 2, (step, first, top)
                measured = first
            heights[step] = 512-measured
        else:
            assert abs(corner-[242, 244, 245]).max() < 5, (step, corner)
    # A blank patch between the heading and first line overlays a sender name.
    # Transparent backdrops need a light backing in this light desktop run.
    patch = crop(frames["middle"], scale, (104, 237, 275, 251))
    if not mac:
        assert (patch.min(2) < 190).sum() < 52*scale**2, "background text showing through"
    return heights


def replay(folder, host, scale):
    print(host, scale, flush=True)
    rows, conditions = read_rows(folder, host, STEPS)
    frames, focus = {}, {}
    mac = host == "mac"
    for row in rows:
        step = row["state"]
        assert row["title"] == "Dispatch" and row["windows"] == 1
        if mac:
            info = conditions[step+".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == scale
        elif host == "windows":
            assert row["size"] == [704, 512] and row["dpi"] == 96
        else:
            focus[step] = check_access(row)
        frame = rgb(folder/(step+".png"))[32 if mac else 0:]
        assert frame.shape == (512*scale, 704*scale, 3), (step, frame.shape)
        frames[step] = frame

    def changed(a, b, box):
        x, y = [crop(frames[s], scale, box).astype(np.int16) for s in (a, b)]
        return float((abs(x-y).max(2) > 12).sum())/scale**2

    edges = measure_actions(frames, scale)
    heights = measure_panels(frames, scale, mac)
    changes = {}
    for name, a, b, box, minimum in [
        ("rowGlass", "clear", "frost", (34, 123, 670, 337), 1500),
        ("sheetGlass", "pointer", "frosted", (32, 370, 670, 492), 1100),
        ("scrolled", "middle", "scroll", (28, 236, 668, 506), 6500),
        ("restored", "dismiss", "reset", (35, 122, 677, 418), 5500),
    ]:
        area = changed(a, b, box)
        assert area > minimum, (host, scale, name, area)
        changes[name] = area

    # Keep the pointer and release hover out of comparisons. Movement on
    # Wayland includes the cursor in the compositor's screenshot.
    for a, b, box in [
        ("start", "reset", (25, 120, 678, 426)),
        ("start", "unpin", (25, 120, 678, 426)),
        ("revert", "reject", (26, 125, 678, 187)),
        ("show", "small", (28, 380, 666, 505)),
        ("middle", "snap", (28, 238, 666, 505)),
        ("middle", "top", (28, 238, 666, 505)),
        ("raise", "release", (28, 246, 666, 505)),
        ("reader", "reopen", (12, 74, 672, 502)),
    ]:
        area = changed(a, b, box)
        assert area < (420 if host == "wayland" else 25), (host, scale, a, b, area)
    return dict(frames=len(frames), scale=scale, actionEdgesPt=edges, sheetHeightPt=heights,
                changedAreaPt2=changes, focus=focus)


def verify(folder, host):
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale)
                for name in ("x11", "wayland") for scale in (1, 2)}
    return replay(folder, host, 1)


if __name__ == "__main__":
    run(ARCHIVE, verify)
