#!/usr/bin/env python3
"""Replay grouped tabs, adaptive panes and a moving tab accessory in Atlas."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/atlas-desktop"


def plan():
    steps = [
        "start", "saved 269 474", "onRoute 352 416", "map 108 474", "onMap 352 416",
        "route 269 474", "compact F2", "regular F3", "mirrored 552 70", "standard 552 70",
        "vertical F4", "compactAgain F2", "normal F5", "refocus 269 474",
    ]
    # Reuse the studio tour between the two editor sequences, substituting
    # platform accessibility actions for one press in each placement.
    tour = [line.split(":") for line in (ROOT / "ports/atlas.steps").read_text().splitlines()]
    names = [line[0] for line in tour]
    for name, title, scale, action in tour[names.index("weather"):names.index("focus")]:
        assert title == "Atlas" and scale == "1"
        if name in ("next", "roundtrip"):
            action = "invoke Next_stop"
        steps.append(f"{name} {action.replace(',', ' ')}")
    steps.extend([
        "grip hold 108 474", "reach move 435 474", "cancel escape", "late release",
        "again hold 108 474", "across move 595 474", "backtrack move 269 474", "land release",
        "supersede hold 269 474", "ahead move 595 474", "override home", "stale release",
    ])
    return [dict(mode="atlas", width=704, height=512, atlas=True, steps=steps)]


# A hidden window starts its programmatic transition on the first draw
# after an AX action. Record another draw after the spring settles.
MAC_ACTIONS = ["axWeather invoke Weather", "axSettled", "axReselect invoke Weather",
               "axFirst invoke Notes", "axRestored"]


def inputs():
    commands = []
    position = None
    for step in plan()[0]["steps"] + MAC_ACTIONS:
        args = step.split()
        if args[1:2] == ["invoke"]:
            args = [args[0], "ax", args[2].replace("_", " ")]
        if args[1:2] in (["hold"], ["move"]):
            position = args[2:]
        if args[1:] == ["release"]:
            assert position
            args.extend(position)
            position = None
        if len(args) == 2:
            args[1] = args[1].lower()
        args += ["wait", "450"]
        commands.append(":".join(args))
    return "\n".join(commands)


def capture(out):
    import control_replay

    def launch(folder):
        return ["--atlas-study"], dict(os.environ, GLASS_TRACE_FIXTURE="1", GLASS_REPLAY_TAB_PEERS="1")

    control_replay.capture(out, "atlas", inputs(), extra=("../quill/report.rs", "../quill/note.txt"),
                           launch=launch)


MODEL = runpy.run_path(str(ROOT / "scripts/verify-atlas.py"))
SEQUENCE = ROOT / "evidence/interaction/apple-27/catalog/0.3/sequence"
NATIVE = ARCHIVE.parent / "atlas-adaptive/native"
STEPS = [s.split()[0] for s in plan()[0]["steps"] + MAC_ACTIONS]
# Commit boundaries are independent of the held lens's tentative target.
CHOICES = {
    "saved": 1, "map": 0, "route": 1, "weather": 2, "tides": 3, "wrap": 0, "back": 3,
    "first": 0, "last": 3, "west": 1, "swapped": 0, "return": 1, "compactweather": 2,
    "compacttides": 3, "compactwrap": 0, "land": 1, "override": 0, "axWeather": 2, "axFirst": 0,
}
PREVIEW = dict(grip=0, reach=2, again=0, across=3, backtrack=1, supersede=1, ahead=3)
ACTIONS = {"onRoute", "onMap", "inline", "next", "roundtrip"}
ROLES = {
    "mac": (None, "AXRadioButton", "AXButton"),
    "ubuntu": ("page tab list", "page tab", "button"),
    "windows": ("Tab", "TabItem", "Button"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def proposal(ink, scale, vertical=False, mirrored=False, compact=False):
    """Check all foreground ink, including the space left by a hidden companion."""
    h, w = ink.shape
    y, x = np.where(ink)
    x = (x - w/2 + .5) / scale
    y = (y - h/2 + .5) / scale
    assert len(x) and max(abs(x)) < 145 and max(abs(y)) < (78 if vertical else 18)
    index = (y > 0 if vertical else x > 0) ^ mirrored
    labels = [np.ones(len(x), dtype=bool)] if compact else [~index, index]
    centers, widths = [], []
    for i, label in enumerate(labels):
        assert label.sum()/scale**2 > 48
        cx, cy = [float((a[label].min()+a[label].max())/2) for a in (x, y)]
        sign = 0 if compact else (2*i-1) * (-1 if mirrored else 1)
        assert abs(cx - (0 if vertical else sign*77.5)) <= 2, (cx, cy)
        assert abs(cy - (sign*60 if vertical else 0)) <= 3, (cx, cy)
        centers.append(round(cx, 2))
        widths.append(float(np.ptp(x[label])) + 1/scale)
    assert 34 <= widths[0] <= 67 and (compact or widths[1] > widths[0]*1.2), widths
    return centers


def references():
    result = {}
    for device in ("iPhone", "iPad"):
        data = read(SEQUENCE / f"{device}.json")
        shots = read(SEQUENCE / f"{device}-states.json")["attempts"][0]["compared"]
        for theme in ("light", "dark"):
            mode = data["modes"][theme]
            assert mode["status"] == 0
            measured = {}
            for tag, title in [("compact", "Compact proposal"), ("regular", "Regular proposal"),
                               ("tabs", "Selected library tab")]:
                test = "testTabActions" if tag == "tabs" else "testArrangement"
                controls = {"TabSection", "tabViewBottomAccessory"} if tag == "tabs" else {"ArrangementView"}
                assert controls <= data["plan"][test]["targets"].keys()
                cfg = mode["conditions"][test]
                assert mode["tests"][test] == "Passed" and cfg["appearance"] == theme
                assert cfg["os"].startswith("Version 27.") and not cfg["reduceMotion"]
                assert not cfg["reduceTransparency"] and not cfg["increaseContrast"]
                path = NATIVE / f"{device}-{theme}-{tag}.png"
                record, = [r for r in shots if r["appearance"] == theme and r["state"] == f"{test} {title}.png"]
                assert sha256(path.read_bytes()).hexdigest() == record["pngSHA256"][0]
                image = MODEL["rgb"](path)
                s, w, h = cfg["scale"], cfg["width"], cfg["height"]
                assert image.shape == (h*s, w*s, 3)
                if tag != "tabs":
                    cy = 415 if device == "iPhone" else 560
                    pane = MODEL["crop"](image, s, (w//2-155, cy-120, w//2+155, cy+120))
                    ink = pane.max(2) < 95 if theme == "light" else pane.min(2) > 170
                    measured[tag] = proposal(ink, s, compact=tag == "compact")
                    continue
                # Saved is in the bottom rail on iPhone and Library in the top
                # rail on iPad. Both expose the action at the bottom.
                r, g, b = image.astype(np.int16).transpose(2, 0, 1)
                blue = (b-g > 60) & (g-r > 42) & (b > 180)
                for x, y in ([(201, 820), (201, 759)] if device == "iPhone"
                             else [(471, 96), (410, 1136)]):
                    ys, xs = np.where(blue[(y-22)*s:(y+22)*s])
                    assert len(ys)/s**2 > 100 and abs(float(np.median(xs))/s-x) < 10
            result[f"{device}/{theme}"] = dict(os=cfg["os"], labelCentersPt=measured)
    return result


def binding(step):
    seen = STEPS[:STEPS.index(step)+1]
    choices = [CHOICES[name] for name in seen if name in CHOICES]
    state = dict(key=choices[-1] if choices else 0, changes=len(choices), stop=len(ACTIONS.intersection(seen)) % 3)
    state.update(mini=("mini" in seen and "clear" not in seen) or ("collapsed" in seen and "expand" not in seen),
                 swap="reorder" in seen and "order" not in seen, hide=step == "hide",
                 slim="narrow" in seen and "wide" not in seen, overlay="cover" in seen and "stack" not in seen,
                 flip=step == "mirrored" or ("mirror" in seen and "beside" not in seen),
                 frost="frost" in seen and "original" not in seen,
                 proposal=dict(compact=1, regular=2, mirrored=2, standard=2, vertical=3, compactAgain=1).get(step, 0))
    return state


def slots(state):
    if state["hide"]:
        return [190, 514], 320.5
    return ([82, 188, 299, 405], 103.25) if state["mini"] else ([109, 269, 435, 595], 157.5)


def peers(step, nodes, host, state):
    group, tab, button = ROLES[host]
    name, box, selected = ("label", "frame", "value") if host == "mac" else ("name", "bounds", "selected")
    switches = {"Padded", "Mini", "Swap", "Hide", "Slim", "Overlay", "Flip", "Frost"}
    toggles = [n for n in nodes if n[name] in switches]
    assert len(toggles) == len(switches) and {n[name] for n in toggles} == switches, (step, toggles)
    assert {n[name] for n in toggles if n[selected]} == {k.title() for k, v in state.items() if v is True}
    groups = ["Logbook"] if state["hide"] else ["Logbook", "Forecast"]
    tabs = sorted((n for n in nodes if n["role"] == tab), key=lambda n: n[box][0])
    if group:
        sections = sorted((n for n in nodes if n["role"] == group), key=lambda n: n[box][0])
        assert [n[name] for n in sections] == groups, (step, sections)
        for i, section in enumerate(sections):
            left, top, width, height = section[box]
            length = 644 if state["hide"] else 209.25 if state["mini"] else 318
            assert abs(left - (30+i*(length+8))) <= 1 and abs(width-length) <= 1, (step, section)
            assert abs(top+height-490) <= 1 and abs(height-(32 if state["mini"] else 54)) <= 1
    else:
        assert [n["parent"] for n in tabs] == [title for title in groups for _ in range(2)]
    centers, width = slots(state)
    names = MODEL["TABS"][:len(centers)]
    if state["swap"]:
        names[:2] = names[:2][::-1]
    current = MODEL["TABS"][0 if state["hide"] else state["key"]]
    assert [n[name] for n in tabs] == names and [n[name] for n in tabs if n[selected]] == [current], step
    for n, center in zip(tabs, centers, strict=True):
        x, y, w, h = n[box]
        assert n["enabled"] and abs(x+w/2-center) <= 1 and abs(y+h/2-474) <= 1, (step, n)
        # The UIA child canvas occupies the content box inside the 2 pt
        # focus border. AX and AT-SPI expose the full target.
        inset = 2 if host == "windows" else 0
        assert abs(w + 2*inset - width) <= 1 and abs(h + 2*inset - 32) <= 1, (step, n)
    actions = [n for n in nodes if n["role"] == button and n[name] == "Next stop"]
    assert len(actions) == 1, (step, actions)
    action = actions[0]
    expected = [532, 460, 94, 28] if state["mini"] else [305, 402, 94, 28]
    assert action["enabled"] and np.allclose(action[box], expected, atol=1), (step, action)
    focus = [n[name] for n in tabs+[action] if n["focused"]]
    accessory = step in ACTIONS or STEPS.index("inline") <= STEPS.index(step) < STEPS.index("compactweather")
    target = [] if step == "start" else ["Next stop" if accessory else current]
    assert focus == target, (host, step, focus, target)
    return names.index(current)


def accent(image, s, step, state, index, dark):
    centers, _ = slots(state)
    # On programmatic selection the first hidden draw starts the spring
    # from the previous committed label. Check its final slot separately.
    departure = {"axWeather": 0, "axFirst": 2}
    target = departure.get(step, PREVIEW.get(step, index))
    center = centers[target]
    bar = image[465*s:483*s].astype(np.int16)
    # Subpixel rendering on Linux puts blue and red fringes on neutral
    # text. Integrate signed blue excess relative to the adjacent face.
    # A genuine accent survives cancellation across the entire glyph run.
    blue, ink = [], []
    for x in centers:
        crop = bar[:, (x-36)*s:(x+36)*s]
        edges = np.concatenate((crop[:, :4*s], crop[:, -4*s:]), axis=1)
        delta = crop - np.median(edges, axis=1, keepdims=True)
        blue.append(float((delta[:, :, 2] - delta[:, :, 0]).sum())/s**2)
        ink.append(np.where(abs(delta).max(2) > 90)[1])
    assert blue[target] > 8000 and max(blue[:target]+blue[target+1:]) < 7000, (step, blue)
    x = ink[target]
    assert len(x) and abs((int(x.min()) + int(x.max()) + 1)/(2*s) - 36) < 3, (step, center)
    if step not in PREVIEW and step not in departure:
        seam = (center + centers[target ^ 1]) // 2
        direction = 1 if target % 2 else -1
        a, b = [float(np.median(bar[:, (i-4)*s:(i+4)*s].mean(2))) for i in
                (seam+14*direction, seam-14*direction)]
        assert (b-a if dark else a-b) > 4, (step, "selection face", a, b)
    return (int(np.ptp(x))+1)/s


def route_contrast(image, scale):
    # Use the same client-space crops on every host. Percentiles include
    # antialiasing and the gradient under the label, not just token colors.
    crops = dict(logbook=(154, 438, 224, 456), forecast=(480, 438, 550, 456),
                 nextStop=(315, 408, 389, 424), route=(232, 466, 306, 482),
                 tides=(556, 466, 630, 482), distance=(530, 215, 620, 280))
    scores = {}
    for label, box in crops.items():
        rgb = MODEL["crop"](image, scale, box)/255.
        linear = np.where(rgb <= .04045, rgb/12.92, ((rgb + .055)/1.055)**2.4)
        y = linear @ np.array([.2126, .7152, .0722])
        low, high = np.percentile(y, [1, 99])
        scores[label] = round(float((high + .05)/(low + .05)), 2)
    return scores


def grade(folder, host):
    rows = read(folder / "states.json")
    mac = host == "mac"
    s = int(rows[0]["scale"]) if mac else 1
    expected = STEPS if mac else STEPS[:-len(MAC_ACTIONS)]
    assert [r["step"] for r in rows] == expected
    filenames = {k+".png" for k in expected}
    dark = mac and folder.name == "dark"
    widths, charts, labels, changes = {}, {}, {}, {}
    frames = {}
    for row in rows:
        step = row["step"]
        if mac:
            assert row["device"] and row["appearance"].lower() == folder.name
            assert row["scale"] == s and s in (1, 2) and not row["contrast"] and not row["reduced"]
        state = binding(step)
        observed = row["state" if mac else "status"]
        assert observed == state, (host, step, observed, state)
        index = peers(step, row["ax" if mac else "peers"], host, state)
        file = row.get("image", step+".png")
        assert file in filenames
        image = MODEL["rgb"](folder/file)
        assert image.shape == (512*s, 704*s, 3)
        widths[step] = accent(image, s, step, state, index, dark)
        if step == "route":
            scores = route_contrast(image, s)
            assert min(scores.values()) >= 4.5, (host, scores)
        # The editor stays visible during a drag and when a selected
        # Forecast destination is hidden. Exclude the insertion caret.
        if step == "map":
            note = MODEL["crop"](image, s, (98, 150, 606, 330)).astype(np.int16)
            assert float(np.std(note)) > 10
        if step in {"hide", "grip", "reach", "late", "again", "across", "backtrack", "stale"}:
            body = MODEL["crop"](image, s, (98, 150, 606, 330)).astype(np.int16)
            assert float((abs(body-note).max(2) > 24).mean()) < .01, (host, step)
        if state["proposal"]:
            panel = MODEL["crop"](image, s, (197, 121, 507, 361))
            labels[step] = proposal(panel.mean(2) < 165, s, vertical=step == "vertical",
                                    mirrored=state["flip"], compact=state["proposal"] == 1)
        elif state["key"] and not state["hide"]:
            enabled = {k.title() for k,v in state.items() if v is True}
            charts[step] = MODEL["check_chart"](image, s, step, state["key"], enabled)["placement"]
        if step in ("saved", "onRoute", "map", "onMap", "mini", "inline", "clear", "frost",
                    "next", "collapsed", "roundtrip"):
            frames[step] = image
    assert labels["compact"] == labels["compactAgain"] and labels["regular"] == labels["standard"]
    assert set(charts.values()) == {"beside", "below", "bottom overlay", "trailing overlay"}
    growth = {}
    for held, rest in [("grip", "original"), ("reach", "weather"), ("again", "late"), ("across", "tides"),
                       ("backtrack", "land"), ("supersede", "land"), ("ahead", "tides")]:
        growth[held] = round(widths[held]/widths[rest], 3)
        assert 1.04 <= growth[held] <= 1.4, (host, held, growth[held])
    assert widths["original"] == widths["late"] == widths["stale"]
    for a, b, box, minimum in [
        ("saved", "onRoute", (96, 402, 298, 430), 60), ("map", "onMap", (96, 402, 298, 430), 60),
        ("mini", "inline", (465, 460, 530, 488), 8), ("frost", "next", (96, 402, 298, 430), 60),
        ("collapsed", "roundtrip", (465, 460, 530, 488), 8), ("clear", "frost", (30, 400, 674, 490), 400),
    ]:
        before, after = [MODEL["crop"](frames[k], s, box).astype(np.int16) for k in (a, b)]
        changes[b] = float((abs(before-after).max(2)>12).sum())/s**2
        assert changes[b] > minimum, (host, b, changes[b])
    return dict(states=len(rows), tabChanges=binding(expected[-1])["changes"], accessoryActions=len(ACTIONS),
                labelCentersPt=labels, charts=len(charts), heldToRestWidth=growth, changedAreaPt2=changes,
                routeContrast=scores)


def check_run(folder):
    """Grade the original host capture or its deduplicated archive."""
    if (folder / "host.txt").is_file():
        details = (folder / "host.txt").read_text()
        assert "macOS" in details and "Xcode" in details
        return {f"mac/{theme}": grade(folder / theme, "mac") for theme in ("light", "dark")}
    details = read(folder / "host.json")
    if details["os"] == "Windows 11":
        assert details["build"] and details["dpi"] == 96
        host = "windows"
    else:
        assert details["os"].startswith("Ubuntu") and details["machine"] == "aarch64"
        assert details["backend"] == "x11" and details["scale"] == 1
        host = "ubuntu"
    return {host: grade(folder / "atlas", host)}


def verify(root):
    before = route_contrast(MODEL["rgb"](root / "before-dark-route.png"), 2)
    assert max(before.values()) < 3
    result = dict(swiftUI=references(), priorDarkRouteContrast=before)
    for host in ("mac", "windows", "ubuntu"):
        run = check_run(root / host)
        assert all(key.split("/")[0] == host for key in run)
        result.update(run)
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to check captures.")
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group()
    command.add_argument("--plan", type=Path)
    command.add_argument("--mac", type=Path)
    command.add_argument("--check-run", type=Path, help="Check a fresh Mac or guest capture in isolation")
    command.add_argument("--captures", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        capture(args.mac.resolve())
    elif args.check_run:
        print(json.dumps(check_run(args.check_run), indent=2))
    else:
        print(json.dumps(verify(args.captures), indent=2))
