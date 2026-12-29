#!/usr/bin/env python3
"""Compare form paint, native editing peers and focus to the Mac and SwiftUI captures."""

import argparse
import itertools
import json
import runpy
from pathlib import Path

import numpy as np

MAC = runpy.run_path(str(Path(__file__).with_name("verify-desktop-forms.py")))


def plan():
    for mode, _, lines in MAC["plan"]("light"):
        grouped = mode in ("boxes", "fields")
        steps, panes = [], []
        for line in lines:
            name, *args = line.split()
            if not args:
                command = ""
            elif args[0] == "width":
                panes.append("-".join(args[1:]))
                command = "F5"
            elif args[0] == "large":
                command = "F6"
            elif args[0] == "edit":
                command = "edit " + args[1]
            elif args[0] == "key":
                command = args[1].replace("tab", "Tab")
            else:
                assert args[0] == "click"
                command = " ".join(args[1:])
            steps.append(f"{name} {command}".strip())
        if not grouped:
            # Tap the second label after the reflow. Use a point near the
            # leading edge of the text, clear of the surrounding editor.
            steps += [
                f"focus-stacked {222 if mode == 'ar' else 40} {155 if mode == 'de' else 127}",
                "edit-stacked edit Park",
                "undo ctrl-z",
                "normal F6",
                "restored F5",
                "previous shift-Tab",
                "retry edit Pier",
            ]
            panes.append("472-rtl" if mode == "ar" else "472-ltr")
        yield {
            "mode": mode,
            "width": 420 if grouped else 472,
            "height": 288 if grouped else 540,
            "form": ",".join(panes),
            "steps": steps,
        }


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_boxes(image, name):
    # Average SwiftUI's 2× neutral pixels over the matching 1× coverage.
    reference = MAC["pixels"](MAC["GROUP"] / f"light-{name}.png")[:380]
    sample = reference.reshape(190, 2, 420, 2, 3).mean(axis=(1, 3))
    current = image[:190]
    for real, guest in zip(
        MAC["group_masks"](sample), MAC["group_masks"](current), strict=True
    ):
        assert real.any() and np.array_equal(real, guest), "marker moved"
    neutral = np.ptp(sample, axis=2) == 0
    # Exclude the rounded DWM window corners outside the 24 pt content inset.
    neutral[:8] = False
    assert not np.ptp(current, axis=2)[neutral].any(), "unexpected group tint"
    diff = np.abs(current[:, :, 0] - sample[:, :, 0])[neutral]
    assert len(diff) >= 60000 and diff.max() <= 4 and diff.mean() < 1, "group fill"
    return {"mean": round(float(diff.mean()), 4), "peak": float(diff.max())}


def ink_mask(image, item, editor):
    x, y, w, h = item["bounds"]
    inset = 4 if editor else 0
    strip = image[y + inset : y + h - inset, x + inset : x + w - inset]
    # At 1× the editor's subpixel text is not neutral. Use the green
    # channel for coverage and exclude the saturated blue insertion caret.
    ink = strip[:, :, 1] < 185
    if editor:
        ink &= strip[:, :, 2] - strip[:, :, 0] < 190
    return y + inset, ink


def check_edits(step, image, fields, masks):
    # A correct accessibility value can hide an editor that stopped repainting.
    # Compare each change to the previous state at the same width and focus.
    if step in ("focus", "edit", "previous", "retry"):
        field = fields[0]
    elif step in ("tab", "edit-again", "focus-stacked", "edit-stacked", "undo"):
        field = fields[1]
    else:
        return
    _, mask = ink_mask(image, field, True)
    before = {
        "edit": "focus",
        "edit-again": "tab",
        "edit-stacked": "focus-stacked",
        "retry": "previous",
    }
    if step == "undo":
        assert np.array_equal(masks["focus-stacked"], mask), (
            "undo failed to restore ink"
        )
    elif step in before:
        assert np.count_nonzero(masks[before[step]] != mask) >= 32, "stale editor ink"
    else:
        masks[step] = mask


def ink_gaps(image, labels, editors):
    edges = []
    for item in labels + editors:
        top, ink = ink_mask(image, item, item in editors)
        lines = np.flatnonzero(ink.any(axis=1))
        assert len(lines), item
        edges.append(top + int(lines[-1]) + 1)
    return [edges[a] - edges[b] for a, b in ((0, 5), (2, 6), (3, 4))]


def check_focus(image, fields):
    for f in fields:
        x, y, w, _ = f["bounds"]
        strip = image[y - 4 : y, x : x + w]
        blue = strip[:, :, 2] - strip[:, :, 0] > 64
        assert blue.mean() > 0.5 if f["focused"] else not blue.any(), f


def peers(row, windows):
    label, edit = ("Text", "Edit") if windows else ("label", "entry")
    labels, fields = [], []
    for peer in row["peers"]:
        if peer["role"] == label:
            labels.append(peer)
        else:
            assert peer["role"] == edit
            # UIA exposes the inner content, AT-SPI the whole bordered field.
            if windows:
                peer = dict(
                    peer, bounds=MAC["editor_bounds"]({"frame": peer["bounds"]})
                )
            assert peer["enabled"]
            fields.append(peer)
    return labels, fields


def check_editors(row, model, image, windows, width):
    labels, fields = peers(row, windows)
    assert len(fields) == 2
    assert [t["name"] for t in labels] == [
        t["value"] for t in MAC["statics"](model["ax"])
    ]
    expected = [
        (e["label"], e["value"], e["focused"]) for e in MAC["editors"](model["ax"])
    ]
    step = row["step"]
    if step != model["step"]:
        # Extra guest probes cover label activation *after* stacking, undo,
        # reflow back to two columns and the first edit after back-tab.
        first = step in ("previous", "retry")
        expected = [
            (expected[0][0], "Pier" if step == "retry" else "Walk", first),
            (expected[1][0], "Park" if step == "edit-stacked" else "Hill", not first),
        ]
    assert [(f["name"], f["value"], f["focused"]) for f in fields] == expected
    for node in labels + fields:
        x, y, w, h = node["bounds"]
        assert 0 <= x < x + w <= width and 0 <= y < y + h <= len(image), node
    check_focus(image, fields)
    return labels, fields


def check_group_fields(labels, fields, width, large):
    (title,) = labels
    x, y, w, h = title["bounds"]
    assert x == 34 and y == 24 and w <= width - 20
    assert h >= 56 if large else h == 14
    assert [e["bounds"] for e in fields] == [
        [29, y + h + 8 + i * 50, width - 10, 24] for i in range(2)
    ]


def check_trip(labels, fields, width, large, rtl):
    title, hint, second, third, time = (t["bounds"] for t in labels)
    a, b = (e["bounds"] for e in fields)
    assert a[0] == b[0] and a[2:] == b[2:] and a[3] == 24
    assert title[3] == second[3] == third[3] == (32 if large else 16)
    assert time[3] == (52 if large else 26)
    if large:
        assert a[0] == 16 and a[2] == width - 32
        chain = [title, hint, a, second, b, third, time]
        assert all(u[1] + u[3] <= v[1] for u, v in itertools.pairwise(chain))
    else:
        assert (
            a[2] >= 112 and title[1] + title[3] <= hint[1] and hint[1] + hint[3] < b[1]
        )
        assert b[1] + b[3] < time[1]
        for name, value in [(title, a), (hint, a), (second, b), (third, time)]:
            left, right = (value, name) if rtl else (name, value)
            assert right[0] - left[0] - left[2] >= 7, (name, value)


def grade(root):
    host = read(root / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["dpi"] == 96 and host["build"]
    else:
        assert (
            host["scale"] == 1
            and host["backend"] == "x11"
            and host["machine"] == "aarch64"
        )
    report = {"host": host, "frames": 0, "groups": {}, "labeled": {}}
    refs = {r["key"]: r for r in read(MAC["LABEL"] / "states.json")["states"]}
    for case in plan():
        mode = case["mode"]
        folder = root / mode
        rows = read(folder / "states.json")
        models = read(MAC["ARCHIVE"] / "light" / (mode + ".json"))
        masks = {}
        panes = iter(case["form"].split(","))
        width = 372 if mode in ("boxes", "fields") else 472
        rtl, large = mode == "ar", False
        assert len(rows) == len(case["steps"])
        for i, (command, row) in enumerate(zip(case["steps"], rows, strict=True)):
            step, _, action = command.partition(" ")
            path = folder / (step + ".png")
            try:
                assert row["step"] == step
                if action == "F5":
                    size, direction = next(panes).split("-")
                    width, rtl = int(size), direction == "rtl"
                elif action == "F6":
                    large = not large
                model = models[min(i, len(models) - 1)]
                assert i >= len(models) or model["step"] == step
                assert row["status"] == {
                    "width": width,
                    "rtl": rtl,
                    "large": large,
                    "hits": model["hits"],
                }
                image = MAC["pixels"](path)
                assert image.shape == (case["height"], case["width"], 3)
                report["frames"] += 1
                if mode == "boxes":
                    report["groups"][step] = check_boxes(image, step.split("-")[0])
                    continue
                labels, fields = check_editors(
                    row,
                    model,
                    image,
                    windows,
                    width + 24 if mode == "fields" else width,
                )
                if mode == "fields":
                    check_group_fields(labels, fields, width, large)
                    continue
                check_trip(labels, fields, width, large, rtl)
                check_edits(step, image, fields, masks)
                if step == "0":
                    original = [node["bounds"] for node in labels + fields]
                if step in ("2", "restored", "previous", "retry"):
                    assert original == [node["bounds"] for node in labels + fields]
                if step in ("0", "1", "2"):
                    key = f"{mode}-light-{step}"
                    ref = refs[key]["items"]
                    native = MAC["ink_gaps"](
                        MAC["pixels"](MAC["LABEL"] / (key + ".png")), ref, False
                    )
                    gaps = [
                        abs(a - b)
                        for a, b in zip(
                            native, ink_gaps(image, labels, fields), strict=True
                        )
                    ]
                    error = [
                        max(
                            abs(t["frame"][j] - u["bounds"][j])
                            for t, u in zip(MAC["editors"](ref), fields, strict=True)
                        )
                        for j in range(4)
                    ]
                    assert max(gaps) <= 2, gaps
                    assert error[1] <= 2 and error[3] == 0 and max(error) <= 12, error
                    report["labeled"][key] = {
                        "inkGapErrors": gaps,
                        "editorBoundsErrors": error,
                    }
            except AssertionError as e:
                raise AssertionError(f"{path}: {e}") from e
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the archives")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", type=Path)
    group.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(list(plan()), indent=2) + "\n")
    else:
        print(json.dumps(grade(args.captures), indent=2))
