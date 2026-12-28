#!/usr/bin/env python3
"""Compare 24 registered SwiftUI capsules on each renderer and recheck host gestures."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fixture import capsule_geometry, capsule_masks, check_regular_capsule, read_rgb
from glass_replay import check_web_capsules, record_capsules

EVIDENCE = HERE.parent / "evidence"
PROOF = EVIDENCE / "verification/glass-effect"
THEMES = ("light", "dark")
STYLES = ("clear", "regular")
CHARTS = ("backdrop", "backdrop-shifted", "steps-backdrop")


def study(name):
    return runpy.run_path(str(HERE / f"verify-{name}.py"))


def read(path):
    return json.loads(path.read_bytes())


def reference(spec, conditions):
    lens = spec["lens"]
    assert conditions["os"].startswith("Version 27.")
    assert conditions["applicationActive"] and conditions["mainWindow"] and conditions["keyWindow"]
    assert not conditions["reduceMotion"] and not conditions["reduceTransparency"]
    assert (conditions["scale"], lens["scale"], lens["width"], lens["height"], lens["radius"]) == (2, 2, 248, 76, 38)
    assert conditions["gpuiColorScheme"] == ("dark" if lens["dark"] else "light")
    assert conditions["increaseContrast"] == lens["contrast"]
    assert conditions["swiftuiContrast"] == ("increased" if lens["contrast"] else "standard")


def unpack(folder):
    data = read(folder / "manifest.json")
    with Image.open(folder / "capsules.png") as image:
        assert image.mode == "RGB" and image.size == (544, 192 * 24)
        strip = np.asarray(image)
    assert sha256(strip.tobytes()).hexdigest() == data["rgb"]
    keys = ["-".join(k) for k in product(THEMES, ("standard", "increased"), CHARTS, STYLES)]
    assert sorted(data["order"]) == sorted(keys)
    return data["host"], dict(zip(data["order"], np.vsplit(strip, 24), strict=True))


def capture_metal(build, output):
    with tempfile.TemporaryDirectory() as tmp:
        renderer = runpy.run_path(str(HERE / "metal-replay.py"))["Metal"](build, Path(tmp))
        def version(flag):
            return subprocess.check_output(["sw_vers", flag], text=True).strip()
        host = dict(system=version("-productVersion"), build=version("-buildVersion"),
                    adapter=renderer.device, shader=renderer.digest)
        record_capsules(renderer.render, output / "metal", host)


def metrics(native, web):
    # Never pool errors across renderers, regions, materials, or contrasts.
    # check_web_capsules has applied the live gates to each individual chart.
    assert len(web) == 24
    result = {}
    for style in ("clear", "regular", "contrast-clear", "contrast-regular"):
        rows = [native[style][theme][chart] for theme, chart in product(THEMES, CHARTS)]
        result[style] = {key: max(row[key] for row in rows if key in row)
                         for key in sorted(set().union(*rows))}
    result["webgpuPeakInterior"] = max(row["interior"] for row in web.values())
    return result


def optics(folder):
    browser = study("web-glass")
    for spec, _, _, path, _, name in browser["cases"]():
        reference(spec, read(path / "conditions.json")[name + ".png"])
    result = {}
    for name in ("metal", "wgsl", "ordinary"):
        host, frames = unpack(folder / name)
        if name == "metal":
            assert host["adapter"] and host["build"] and host["system"].startswith("27.")
        else:
            assert host["adapter"]["backend_type"] == "Vulkan" and "llvmpipe" in host["adapter"]["device"]
            if name == "wgsl":
                first = host, frames
            else:
                assert first[0]["shader"] != host["shader"]
                assert all(np.array_equal(first[1][key], frame) for key, frame in frames.items())

        def desktop(theme, contrast, chart, style):
            return frames[f"{theme}-{'increased' if contrast else 'standard'}-{chart}-{style}"]

        result[name] = metrics(*check_web_capsules(readback=desktop))
    for renderer in ("virtio", "warp"):
        path = EVIDENCE / "windows/arm64" / renderer

        def windows(theme, contrast, chart, style):
            source = path / ("increased" if contrast else "") / theme
            if chart != "steps-backdrop":
                source /= chart
            return read_rgb(source, f"{style}-hlsl")

        native, web = check_web_capsules(readback=windows)
        assert dict(swiftui=native, webgpu=web) == read(path / "capsules.json")
        result[renderer] = metrics(native, web)
    for engine in ("glass", "webgl"):
        path = EVIDENCE / "web" / engine
        saved = browser["grade"](path, engine == "webgl")
        assert saved == read(path / "results.json")
        browser["check_swiftui_fit"](saved, read(browser["ARCHIVE"] / "results.json"))

        def web_draw(theme, contrast, chart, style):
            return read_rgb(path, f"{theme}-{'increased' if contrast else 'standard'}-{chart}-{style}")

        result["webgpu" if engine == "glass" else engine] = metrics(*check_web_capsules(readback=web_draw))
    return result


def preferences():
    path = EVIDENCE / "macos/preferences"
    mac = study("preferences")["grade"](path)
    assert json.loads(json.dumps(mac)) == read(path / "results.json")
    assert mac["os"].startswith("Version 27.") and list(mac["tint_percent"]) == [0, 25, 50, 75, 100]
    linux = study("desktop-preferences")
    folder = EVIDENCE / "interaction/desktop-preferences"
    linux["verify"](folder, folder, True)
    return linux


def record_dark_windows(linux, source, output):
    reports = {}
    for backend in ("x11", "wayland"):
        directory = source / (backend + "-2")
        data, info = linux["collect"](directory, 2, "material", linux["MATERIAL"])
        reports[backend] = dict(info, rgb=sha256(data.tobytes()).hexdigest(),
                                adapter=[line.strip() for line in (directory / "vulkan.txt").read_text().splitlines()
                                         if line.strip().startswith(("driverInfo", "deviceName"))])
    assert reports["x11"]["rgb"] == reports["wayland"]["rgb"]
    output.mkdir(parents=True, exist_ok=True)
    Image.fromarray(data).save(output / "dark-2-material.png")
    (output / "windows.json").write_text(json.dumps(reports, indent=2)+"\n")


def dark_window(linux, folder):
    prior = EVIDENCE / "interaction/desktop-preferences"
    current = read_rgb(folder, "dark-2-material")
    reports = read(folder / "windows.json")
    for backend in ("x11", "wayland"):
        record = reports[backend]
        assert record["rgb"] == sha256(current.astype(np.uint8).tobytes()).hexdigest()
        assert "llvmpipe" in str(record["adapter"])
        assert {dark for _, dark in record["renders"]} == {"true"}
        assert {contrast for contrast, _ in record["renders"]} == {"true", "false"}
        assert record["focus"] == read(prior/"results.json")[f"dark/{backend}-2/material"]["focus"]

    def extract(strip):
        names = linux["MATERIAL"]
        tiles = np.vsplit(strip, len(names))
        return {name: tile[72:232, 12:508] for name, tile in zip(names, tiles, strict=True)}

    new = extract(current)
    old = extract(read_rgb(prior, "dark-2-material"))
    for name in ("clear", "regular", "frosted"):
        np.testing.assert_array_equal(new[name], new["returned-"+name])
    native = read_rgb(EVIDENCE / "macos/dark", "steps-swiftui-regular")[285:445, 452:948]
    _, masks = capsule_masks(native, 80, scale=2, shoulders=True)
    markers = {}
    for label, frames in (("earlier", old), ("current", new)):
        diff = abs(frames["standard"] - native)
        markers[label] = {name: float(diff[area].mean()) for name, area in masks.items()}
    check_regular_capsule(markers["current"], steps=True, dark=True)

    # Separately expose the failed historical identity check. These masks
    # are exactly those of verify-desktop-preferences.material at 2x.
    _, _, distance = capsule_geometry(native, 80, scale=2)
    baseline = read_rgb(linux["BASELINE"], "dark-2-material")
    controls = dict(zip(linux["ACTIVE"], np.vsplit(baseline, len(linux["ACTIVE"])), strict=True))
    drift = {}
    for name in ("frosted", "standard", "edited"):
        diff = abs(new[name] - controls[name])
        if name != "frosted":
            diff = diff[(distance < -2) | (distance > .25)]
        drift[name] = dict(exact=not diff.any(), channels=int(np.count_nonzero(diff)), peak=int(diff.max()))
    return dict(regular=markers, historicalIdentity=drift)


def gestures():
    # A decorative GlassSurface participates through its host control.
    # Use the lifted switch for pointer travel and keyboard ownership.
    base = EVIDENCE / "interaction/switch"
    switch, drag = study("switch"), study("switch-drag")
    for theme in THEMES:
        mac = switch["compare"](base, theme, False)
        assert mac == read(base / "results.json")[theme] and len(mac["motion"]) == 4
        linux = base / "travel/linux" / theme
        cases = read(linux / "drag-results.json")["windows"]
        for backend, scale in product(("x11", "wayland"), (1, 2)):
            name = f"{backend}-{scale}"
            assert drag["grade"](linux / name, backend, scale) == cases[name]
    win = EVIDENCE / "interaction/forms/windows/light"
    assert study("windows-switch-gesture")["measure"](win) == read(win / "drag-width.json")
    press = study("press-parity")
    folder = press["PROOF"] / "web"
    rows = []
    for engine in ("chromium", "webkit", "firefox"):
        runs = read(folder / (engine + ".json"))["runs"]
        for path in product(("iPhone", "iPad"), ("standard", "reduced"), ("switch-on", "switch-off")):
            key = "/".join(path)
            rows.extend(press["compare"](runs[key], folder / engine / key, *path))
    assert len(rows) == 120
    return {label: np.max([v for name, *v in rows if name == label], axis=0).round(3).tolist()
            for label in ("switch stops", "reduced transit")}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="fresh WGSL and ordinary output directory")
    parser.add_argument("--metal-build", type=Path, help="GPUI OUT_DIR for a new offscreen Metal comparison")
    parser.add_argument("--dark-windows", type=Path, help="fresh 2x material windows in x11-2 and wayland-2")
    args = parser.parse_args()
    if (args.capture or args.metal_build or args.dark_windows) and not all((args.capture, args.metal_build, args.dark_windows)):
        parser.error("fresh runs require --metal-build, --dark-windows and --capture")
    if args.capture:
        capture_metal(args.metal_build, args.capture)
        record_dark_windows(study("desktop-preferences"), args.dark_windows, args.capture)
    folder = args.capture or PROOF
    result = dict(optics=optics(folder), linuxDarkWindow=dark_window(preferences(), folder), webGesture=gestures())
    if args.capture:
        (args.capture / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    else:
        assert result == read(PROOF / "results.json")
    print("168 SwiftUI capsule comparisons passed across seven active glass rendering paths.")
    window = result["linuxDarkWindow"]
    print("Linux dark Regular rim", window["regular"]["current"]["rim"], "vs 7.6 limit")
    print("Separate historical exact-pixel comparison", window["historicalIdentity"])
