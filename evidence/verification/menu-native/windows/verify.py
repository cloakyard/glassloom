"""Compare Windows nested menu checkpoints and the SwiftUI disclosure geometry."""
import argparse
import json
import lzma
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "retina"
tree = runpy.run_path(str(REF / "verify.py"))
stops = tree["tree"]["STOPS"]
panels = tree["tree"]["PANELS"]
roles = ("Layers", "Style", "Weight")
labels = (("Depth contours", "Currents", "Style", "Unavailable", "Soundings", "Reset view"),
          ("No fill", "Ink", "Weight"), ("Fine", "Medium", "Heavy"))
disabled = {"Currents", "Unavailable", "No fill", "Medium"}
expected = ("Layers", "Layers", "Depth contours", "Style", "Ink", "Weight", "Fine", "Weight",
            "Fine", "Heavy", "Layers", "Layers", "Soundings", "Layers")
cases = ("before", "current", "cow", "opaque", "rtl", "bright")
frames = ("first", "style", "child", "grandchild", "skip", "prefix")


def require(value, *args):
    if not value:
        raise ValueError(*args)


def compact(source, out, contact=False):
    out.mkdir()
    for case in (("cow", "opaque") if contact else cases):
        d = source / case
        target = out / case
        target.mkdir()
        data = json.loads((d / "run.json").read_bytes())
        actions = (d / "actions.txt").read_text(encoding="utf-8-sig").splitlines()
        data["actions"] = list(dict.fromkeys(actions))
        data["dispatches"] = sum(s.startswith("menu choose ") for s in actions)
        # Every strip row holds a complete RGB grid at four-pixel spacing.
        raw = d / "preview.bin"
        data["probe"] = np.fromfile(raw, dtype="<i4", count=2).tolist()
        samples = np.fromfile(raw, dtype=[("ms", "<f8"), ("rgb", "u1", (380, 3))], offset=8)
        data["times"] = np.round(samples["ms"], 3).tolist()
        Image.fromarray(samples["rgb"]).save(target / "preview.png", optimize=True)
        # Preserve every UIA role, state and bound. Share repeated states across keys.
        states = []
        for name, rows in data["stages"].items():
            if rows not in states:
                states.append(rows)
            data["stages"][name] = states.index(rows)
        data["states"] = states
        text = json.dumps(data, indent=2)
        text = re.sub(r"\[\s+(?:true|false),[^]]+\]", lambda m: json.dumps(json.loads(m[0])), text)
        (target / "run.json").write_text(text + "\n")
        if contact:
            # Include the second disclosure preview. Keep complete frames
            # in keyboard order so the pixel test can find displaced marks.
            with lzma.open(target / "frames.rgb.xz", "wb") as stream:
                for stage in contact_frames(data):
                    with Image.open(d / (stage + ".png")) as im:
                        require(im.size == (640, 340), case, stage, "wrong capture size")
                        stream.write(im.convert("RGB").tobytes())
        else:
            for stage in (*frames, *data["holds"]):
                with Image.open(d / (stage + ".png")) as im:
                    im.convert("RGB").save(target / (stage + ".png"), optimize=True)


def role_check(data):
    case = data["case"]
    require(data["arch"] == "ARM64" and data["dpi"] == 96 and
            re.fullmatch(r"[0-9]{5}\.[0-9]+", data["build"]) and
            re.fullmatch(r"[0-9A-F]{64}", data["binary"]), case, "unexpected replay host")
    holds = ["hover-75", "hover-150", "hover-470"] if case in ("current", "cow") else []
    require(list(data["stages"]) == stops + holds and list(data["holds"]) == holds,
            case, "input sequence")
    require(data["dispatches"] == 1 and data["actions"] == [
        "menu state None / 0", "menu appearance dark", "menu choose Heavy", "menu state Heavy / 1"
    ], case, "appearance or command")
    require(data["size"] == [640, 340], case, "client size")
    for stage, selection in zip(stops, expected, strict=True):
        states = data["states"][data["stages"][stage]]
        depth = panels.get(stage, 0)
        names = {"Button/Layers"} if not depth else set()
        for index in range(depth):
            names.add("Menu/" + roles[index])
            names.update("MenuItem/" + label for label in labels[index])
        require(set(states) == names, case, stage, "hierarchy", set(states) ^ names)
        for key, (enabled, focused, x, y, w, h) in states.items():
            label = key.split("/")[1]
            require(enabled is (label not in disabled), case, stage, "availability", key)
            require(w > 0 and h > 0 and x >= 0 and y >= 0 and x+w <= 640 and y+h <= 340,
                    case, stage, "out of bounds", key)
            if key.startswith("MenuItem/"):
                require(h == 24, case, stage, key, h)
        for i in range(1, depth):
            x, y, w, h = states["Menu/" + roles[i]][2:]
            left, top, width, _ = states["MenuItem/" + roles[i]][2:]
            require((x+w == left if case in ("rtl", "bright") else x == left+width)
                    and y+5 == top, case, stage, "wrong opening direction or anchor")
        current = [k for k, v in states.items() if v[1]]
        role = ("Menu/" if depth else "Button/") if selection == "Layers" else "MenuItem/"
        require(current == [role + selection], case, stage, "focus", current)


def arrow(row, light, rtl):
    if rtl:
        row = row[:, ::-1]
    crop = row[5:19, -27:-6]
    mark = crop.max(axis=2) < 115 if light else crop.min(axis=2) > 205
    y, x = np.nonzero(mark)
    require(len(x) >= 6 and np.ptp(y) >= 5, "missing chevron", len(x))
    edge = 27 - (x.min()+x.max()+1)/2
    tip = x[(y >= 6) & (y <= 7)]
    ends = x[(y <= 4) | (y >= 9)]
    require(len(tip) and len(ends) and tip.mean() > ends.mean()+1, "reversed chevron")
    return float(edge)


def motion(path, data, images):
    # Check the time series against both independently captured full frames.
    x, y = data["probe"]
    times = np.array(data["times"])
    with Image.open(path / "preview.png") as im:
        require(im.mode == "RGB" and im.size == (380, len(times)), path, "invalid filmstrip")
        grid = np.asarray(im, dtype=float).reshape(-1, 19, 20, 3)
    require(np.all(np.diff(times) > 0) and 0 <= times[0] < 100 and times[-1] > 700,
            path, "missing preview endpoints")
    def ref(key):
        return images[key][y:y+76:4, x:x+80:4].astype(float)
    start, end = ref("first"), ref("style")
    require(np.array_equal(grid[0], start) and np.array_equal(grid[-1], end),
            path, "UI differs from sampled endpoints")
    delta = end - start
    require(abs(delta).mean() > 2, path, "no panel change")
    progress = ((grid - start)*delta).sum(axis=(1, 2, 3))/(delta*delta).sum()
    mid = np.unique(np.round(100*progress[(progress>.1) & (progress<.9)]))
    first, last = [times[progress >= t][0] for t in (.1, .9)]
    require(175 <= first < last, path, "no delayed reveal", first, last)
    # Sample counts depend on the guest and capture rate. Preserve shortfalls
    # in the three-level diagnostic separately from keyboard and tint checks.
    return dict(ms10=round(float(first)), ms90=round(float(last)), intermediate=len(mid),
                three_levels=len(mid) >= 3)


def selection(frame, rect):
    # The Windows fixture uses a zero-red accent in both appearances.
    # A black shadow preserves that channel. The child rim transmits the
    # teal backdrop, so its blue tint is not part of the focus rectangle.
    saturated = frame.copy()
    saturated[frame[:, :, 0] != 0] = 0
    active = tree["tree"]["highlights"](saturated, 1)
    require(active == [rect], "painted focus", active, rect)


def read(case, d, *, original=False, images=None):
    data = json.loads((d / "run.json").read_bytes())
    require(data["case"] == case, case, data["case"])
    role_check(data)
    rtl = case in ("rtl", "bright")
    if images is None:
        images = {}
        for stage in (*frames, *data["holds"]):
            with Image.open(d / (stage + ".png")) as im:
                require(im.mode == "RGB" and list(im.size) == data["size"], case, stage, "wrong frame")
                images[stage] = np.asarray(im, dtype=np.int16)

    for stage, label in zip(stops, expected, strict=True):
        if stage in images:
            controls = data["states"][data["stages"][stage]]
            rect = controls["MenuItem/" + label][2:]
            selection(images[stage], rect)
            if original or stage not in ("style", "weight"):
                active = tree["tree"]["highlights"](images[stage], 1)
                require(active == [rect], case, stage, "original mask", active, rect)
            require(rect[1] == tree["tree"]["ACTIVE_Y"][stage], case, stage, "vertical alignment")

    for stage, elapsed in data["holds"].items():
        # The long wait is the positive control. Pre-fix, only the two
        # shorter jumps left Weight closed after the full stationary wait.
        nominal = int(stage.split("-")[1])
        require(nominal <= elapsed < nominal+65, case, stage, elapsed)
        expanded = case == "cow" or nominal == 470
        controls = data["states"][data["stages"][stage]]
        require(("Menu/Weight" in controls) == expanded and
                ("MenuItem/Medium" in controls) == expanded and
                [k for k, v in controls.items() if v[1]] == ["Menu/Weight" if expanded else "Menu/Style"],
                case, stage, "stationary focus")
        require(np.array_equal(images[stage], images["hover-470"]) == expanded,
                case, stage, "stationary frame")

    def row(stage, label):
        _, _, x, y, w, h = data["states"][data["stages"][stage]]["MenuItem/" + label]
        return images[stage][y:y+h, x:x+w]

    def face(stage):
        area = row(stage, "Style")
        return np.median(area[4:18, 67:82], axis=(0, 1))

    tint = face("child") - face("first")
    style = arrow(row("child", "Style"), case == "bright", rtl)
    weight = arrow(row("grandchild", "Weight"), case == "bright", rtl)
    if case in ("opaque", "before"):
        require(np.all(face("child") == 75), case, "solid fill")
    if case == "bright":
        require(np.all(tint < -15), case, "light material tint")
    return dict(style=style, weight=weight, tint=tint.tolist(), **motion(d, data, images))


def contact_frames(data):
    return [stage for stage in stops if stage in frames or stage == "weight"] + list(data["holds"])


def contact(active, inactive, opaque):
    delta = active - inactive
    # Two columns inside the submenu. The first catches the falling
    # reflection and the next must show the undisturbed panel.
    require(not delta[:, 1].any(), "light spilled past edge")
    if opaque:
        require(not delta.any(), "opaque contact")
    else:
        red, green, blue = delta[:, 0].T
        require((red < -8).all() and (green < 0).all() and (blue > 2).all(), "missing edge light")
    return np.median(delta[:, 0], axis=0).tolist()


def reject(check, *args):
    try:
        check(*args)
    except ValueError:
        return
    raise ValueError("missed negative control", check.__name__)


def grade_contact(base):
    results = {}
    binaries = set()
    for case in ("cow", "opaque"):
        directory = base / case
        data = json.loads((directory / "run.json").read_bytes())
        binaries.add(data["binary"])
        with lzma.open(directory / "frames.rgb.xz") as f:
            raw = np.frombuffer(f.read(), np.uint8).reshape(-1, 340, 640, 3)
        images = dict(zip(contact_frames(data), raw.astype(np.int16), strict=True))
        report = read(case, directory, images=images)
        require(report["style"] == report["weight"] == 18.5, case, "disclosure inset")
        if case == "cow":
            require(report["tint"] == [22, 13, 11], "ancestor tint")
        else:
            for stage in frames:
                with Image.open(HERE / "opaque" / (stage + ".png")) as im:
                    require(np.array_equal(images[stage], im), stage, "opaque changed")
        for preview, entered, label in (("style", "child", "Style"), ("weight", "grandchild", "Weight")):
            controls = data["states"][data["stages"][preview]]
            rect = controls["MenuItem/" + label][2:]
            x, y, width, height = rect
            edge = x + width
            center = y + height // 2
            rows = slice(center - 3, center + 3)
            frame = images[preview]
            region = np.s_[rows, edge:edge+2]
            a, b = frame[region], images[entered][region]
            report[preview + "Contact"] = contact(a, b, case == "opaque")
            report[preview + "OriginalMask"] = tree["tree"]["highlights"](frame, 1)
            # Extend the focus by one pixel on just six scanlines,
            # then remove the last column across the entire row.
            longer = frame.copy()
            longer[rows, edge] = frame[rows, edge-1]
            reject(selection, longer, rect)
            shorter = frame.copy()
            shorter[y:y+height, edge-1] = frame[y:y+height, edge]
            reject(selection, shorter, rect)
            if case == "cow":
                reject(contact, b, b, False)
                reject(contact, a, a, False)
                reject(contact, a[:, ::-1], b[:, ::-1], False)
            else:
                reject(contact, longer[region], b, True)
        results[case] = report
    require(len(binaries) == 1, "different builds in the contact pair")
    if base == HERE / "contact":
        require(results == json.loads((base / "results.json").read_text()), "contact results changed")
    print("Checked 28 Windows keyboard stops, 3 hover jumps, 4 panel contacts and 16 negative controls.")
    return results


def grade(base):
    # Use the original Retina frames and the measured right edge of Style.
    # Different platform font advances make the window position non-portable.
    change, center = tree["read"]("dark", "swiftui")
    reference = json.loads((REF / "after.json").read_bytes())["dark"]["stages"]
    require(list(reference) == stops and all(tree["tree"]["check_event"](row["swiftui"])
            for row in reference.values()), "unexpected SwiftUI command sequence")
    style = reference["style"]["swiftui_boxes_pt"][0]
    inset = style[0] + style[2] - center
    results = {case: read(case, base / case, original=True) for case in cases}
    for stage in frames:
        with Image.open(base / "current" / (stage + ".png")) as a, Image.open(base / "cow" / (stage + ".png")) as b:
            require(np.array_equal(a, b), "keyboard frame changed with hover fix", stage)
    for case, measurement in results.items():
        print(case, measurement)
        for key in ("style", "weight"):
            error = abs(measurement[key] - inset)
            require(error > 5 if case == "before" else error <= 1, case, key, error)
        if case in ("current", "rtl", "before", "cow"):
            error = abs(np.array(measurement["tint"]) - change).max()
            require(error > 40 if case == "before" else error <= 3, case, "RGB delta", error)
    if base == HERE:
        require(results == json.loads((HERE / "results.json").read_bytes()), "measurements changed")
    print("Checked 84 keyboard checkpoints and six single-move hover trials.")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--compact", nargs=2, type=Path, metavar=("RAW", "OUTPUT"))
    inputs.add_argument("--compact-contact", nargs=2, type=Path, metavar=("RAW", "OUTPUT"))
    args = parser.parse_args()
    if args.compact_contact:
        source, out = args.compact_contact
        compact(source, out, contact=True)
        report = grade_contact(out)
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    elif args.compact:
        compact(*args.compact)
        grade(args.compact[1])
    else:
        grade(HERE)
        grade_contact(HERE / "contact")
