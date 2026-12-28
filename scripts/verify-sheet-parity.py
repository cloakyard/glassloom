"""Recompare desktop sheet windows and Web grab handles with SwiftUI 27."""
import argparse
from hashlib import sha256
import itertools
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

from sheet_pixels import frame, read

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
STUDY = EVIDENCE / "interaction/sheet"
PROOF = EVIDENCE / "verification/sheet-parity"
CATALOG = EVIDENCE / "interaction/apple-27/catalog/0.3/sequence"
THEMES = ("light", "dark")
ENGINES = ("chromium", "firefox", "webkit")
DEVICES = {"iPhone": (402, 874, 3), "iPad": (820, 1180, 2)}


def grade(name):
    return runpy.run_path(str(HERE / f"verify-{name}.py"))


def mac(theme, sheet, nested, recovery):
    # Recompute the measurements directly. Older plot writers also regenerate
    # contact sheets on disk, which would change a checkout in CI.
    path = STUDY / theme
    (os, native), (other, public) = [sheet["recording"](path / app, theme) for app in ("swiftui", "gpui")]
    assert os == other and "Version 27." in os and len(native) == len(public)
    result = read(STUDY / "results.json")[theme]
    errors = {k: round(float(abs(panel - public[k][1]).mean()), 3) for k, (_, panel) in native.items()}
    assert result["panel_mae"] == errors and max(errors.values()) < 7
    assert result["focus"] == sheet["FOCUS"]
    for key, grader in (("nested", nested), ("recovery", recovery)):
        pair = [grader["record"](STUDY / key / theme / app, theme) for app in ("swiftui", "gpui")]
        assert pair[0][0] == pair[1][0] == os
        if key == "recovery":
            assert pair[0][2] == pair[1][2] == recovery["STEPS"]
        else:
            panel = nested["panel"]
            diff = {name: round(float(abs(panel(pair[0][1][name])-panel(pair[1][1][name])).mean()), 3)
                    for name, focus in nested["FOCUS"].items() if focus in (2, 3)}
            assert diff == read(STUDY / "nested/results.json")[theme]["panel_mae"] and max(diff.values()) < 7
    motion = {}
    for mode in ("standard", "reduced"):
        data = grade("sheet-motion")["verify"](STUDY / "motion" / mode, theme, mode == "reduced", None)[0]
        assert data == read(STUDY / "motion/results.json")[theme][mode]
        motion[mode] = {key: data[key] for key in ("travel_mae_pt", "ring_error_ms")}
    interrupts = grade("sheet-interrupts")["compare"](STUDY / "interruptions", theme, None, False)
    assert interrupts == read(STUDY / "interruptions/results.json")[theme]
    dialogs = grade("row-action-parity")
    rows = dialogs["PROOF"] / "mac" / theme
    swift, rust = [read(rows / app / "observations.json")["states"] for app in ("swiftui", "gpui")]
    dialogs["check_sheet_focus"](rust, {row["state"]: row for row in swift})
    return dict(os=os, checkpoints=len(sheet["FOCUS"]), max_panel_mae=max(errors.values()),
                nested=len(nested["FOCUS"]), recovery=len(recovery["STEPS"]), motion=motion,
                interrupts=interrupts["checkpoints"], ax=sum(row["focusedRole"] == "AXSheet" for row in rust))


def desktop():
    sheet, nested, recovery = [grade(name) for name in ("sheet", "sheet-nested", "sheet-recovery")]
    uia = grade("windows-overlays")
    out = {}
    for theme in THEMES:
        path = STUDY / "windows" / theme
        data = uia["sheet"](path, theme)
        assert data == read(path / "results.json")
        windows = dict(matched=data["matched_states"], assistive=data["client_steps"],
                       max_panel_mae=max(r.get("panel_rgb_mae", 0) for r in data["results"].values()))
        linux = {}
        for study, grader in (("", sheet), ("nested", nested), ("recovery", recovery)):
            folder = STUDY / study / "linux" / theme
            data = grader["linux"](folder, theme)
            assert data == read(folder / "results.json")
            linux[study or "main"] = sum(map(len, data["receipts"].values()))
        # Compare X11 and Wayland to the same focused SwiftUI pane as
        # Windows. Average 2x images into a common sRGB point grid.
        errors = []
        for backend, scale, name in itertools.product(("x11", "wayland"), (1, 2), ("open", "tab", "wrap", "reopen")):
            actual = frame(STUDY / "linux" / theme / f"{backend}-{scale}", name)
            actual = actual.reshape(340, scale, 360, scale, 3).mean(axis=(1, 3))
            # Outside --study the Linux example requests .strength(0.5)
            # from the first open. Pair with Regular glass at the same focus.
            matching = "space-tab" if name == "tab" else "glass"
            native = uia["native_rgb"](STUDY / theme / "swiftui", matching)
            errors.append(uia["mean_error"](abs(actual-native), [36, 92, 288, 156]))
        linux.update(max_panel_mae=max(errors), compared_panels=len(errors))
        assert max(max(errors), windows["max_panel_mae"]) < 15, errors
        out[theme] = dict(macOS=mac(theme, sheet, nested, recovery), windows=windows, linux=linux)
    dispatch = grade("dispatch")
    for host in ("windows", "linux"):
        folder = dispatch["ARCHIVE"] / host
        data = dispatch["verify"](folder, host)
        assert data == read(folder / "results.json")
        for run in ([data] if host == "windows" else data.values()):
            heights = run["sheetHeightPt"]
            for stages, target in ((("show", "small"), 176), (("middle", "snap"), 350),
                                   (("raise", "interrupt", "release"), 456)):
                assert all(abs(heights[s] - target) <= 2 for s in stages)
    return out


def grip(path, device, top):
    width, height, scale = DEVICES[device]
    with Image.open(path) as image:
        assert image.size == (width * scale, height * scale)
        x, y = width // 2, round(top)
        strip = image.crop(((x-44)*scale, (y+4)*scale, (x+44)*scale, (y+14)*scale))
        pixels = np.asarray(strip.convert("RGB")).mean(axis=2)
    ys, xs = np.where(abs(pixels - pixels[:, :2].mean(axis=1)[:, None]) > 24)
    assert len(xs) and abs((int(xs.min())+int(xs.max())+1)/2 - 44*scale) <= 1, path
    assert abs(float(ys.min())/scale - 2) <= 1
    return [round((int(np.ptp(axis))+1)/scale, 3) for axis in (xs, ys)]


def mobile(device, theme):
    inputs = read(CATALOG / f"{device}.json")["modes"][theme]
    assert inputs["status"] == 0 and inputs["tests"]["testPanels"] == "Passed"
    info = inputs["conditions"]["testPanels"]
    assert info["appearance"] == theme and info["os"] == "Version 27.3 (Build 24C64)"
    width, height, scale = DEVICES[device]
    assert (info["width"], info["height"], info["scale"]) == DEVICES[device]
    assert not any(info[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    images = read(CATALOG / f"{device}-states.json")["attempts"][0]["compared"]
    stages = {}
    for key, title in (("small", "Sheet after partial pull"), ("large", "Expanded sheet")):
        path = PROOF / "native" / f"{device}-{theme}-{key}.png"
        original, = [row for row in images if row["appearance"] == theme and row["state"] == f"testPanels {title}.png"]
        assert sha256(path.read_bytes()).hexdigest() == original["pngSHA256"][0]
        # Search the flat section of the top edge, clear of title and handle.
        expected = {"iPad": (880, 32), "iPhone": (564, 62)}[device][key == "large"]
        x = (width//2+85)*scale
        with Image.open(path) as im:
            column = np.asarray(im.crop((x, 0, x+1, height*scale)).convert("RGB")).mean(axis=(1, 2))
        def edge(y):
            start = (y-3)*scale
            diff = np.abs(np.diff(column[start:(y+3)*scale]))
            assert max(diff) > 15, path
            return round((start + int(diff.argmax()) + 1) / scale, 3)
        top = edge(expected)
        bottom = 1160 if device == "iPad" else 866 if key == "small" else height
        assert abs(top-expected) <= 1 and (bottom == height or abs(edge(bottom)-bottom) <= 1)
        stages[key] = dict(top=top, bottom=bottom, grip=grip(path, device, top))
    return stages


def web(folder, native, previous):
    rows = read(folder / "trace.json")
    assert len(rows) == 12
    keys = {(row["engine"], row["device"], row["colorScheme"]) for row in rows}
    assert keys == set(itertools.product(ENGINES, DEVICES, THEMES))
    widths, heights, edges = [], [], {}
    for row in rows:
        engine, device, theme = row["engine"], row["device"], row["colorScheme"]
        assert row["input"] == ("touch" if engine == "chromium" else "mouse")
        small, large = (302, 812) if device == "iPhone" else (280, 1128)
        assert row["final"] == dict(dismissals=3, changes=[large, small, large, small])
        for name, stop in (("small", small), ("large", large)):
            state = row[name]
            assert state["orientation"] == "vertical" and state["value"] == stop
            assert state["min"] == small and state["max"] == large
            assert state["changes"] == ([] if name == "small" else [large])
            box = state["box"]
            assert min(state["target"][axis] for axis in ("width", "height")) >= 44
            assert box["height"] == stop and box["width"] == (386 if device == "iPhone" else 580)
            ref = native[device][theme][name]
            error = max(abs(box["y"] - ref["top"]), abs(box["y"]+stop - ref["bottom"]))
            key = f"{device}_{name}"
            edges[key] = max(round(error, 3), edges.get(key, 0))
            measured = grip(folder / engine / device / theme / f"{name}.png", device, box["y"])
            widths.append(abs(measured[0] - ref["grip"][0]))
            heights.append(abs(measured[1] - ref["grip"][1]))
    if not previous:
        assert max(widths) <= 2 and max(heights) <= .5, (widths, heights)
        assert all(error <= (8 if key == "iPhone_large" else 1) for key, error in edges.items()), edges
    return dict(captures=len(widths), max_width_error=round(max(widths), 3), max_height_error=round(max(heights), 3), edge_error=edges)


def verify(folder):
    native = {dev: {theme: mobile(dev, theme) for theme in THEMES} for dev in DEVICES}
    before = web(PROOF / "web/before", native, True)
    after = web(folder, native, False)
    assert after["max_width_error"] < before["max_width_error"]
    assert after["edge_error"]["iPad_small"] < before["edge_error"]["iPad_small"]
    cases = read(PROOF / "interruptions.json")
    assert len(cases) == 24
    assert {(r["engine"], r["viewport"]["width"], r["colorScheme"], r["reduced"]) for r in cases} == set(
        itertools.product(ENGINES, [402, 820], THEMES, (True, False)))
    for r in cases:
        assert r["routed"]["returnDelta"] == 0 and r["routed"]["expandedDelta"] == -420
        assert r["compact"]["rendered"] == 364 and r["restored"]["rendered"] == r["tapped"] == 700
        assert r["reads"] == 0 and abs(r["pull"]-(0 if r["reduced"] else 31)) <= 1
        assert len(r["catches"]) == (0 if r["reduced"] else 3)
        for event in r["catches"]:
            if "recoil" in event:
                assert abs(event["recoil"]+8) < 1
            else:
                assert abs(event["first"]+8) < 1 and abs(event["second"]+48) < 1
    return dict(native=native, before=before, after=after, interruptions=len(cases), desktop=desktop())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--web", type=Path, default=PROOF / "web/after")
    args = parser.parse_args()
    result = verify(args.web)
    if args.check_recorded or args.web != PROOF / "web/after":
        assert result == read(PROOF / "results.json")
    else:
        (PROOF / "results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Verified desktop and browser sheet geometry, interactions and focus")
