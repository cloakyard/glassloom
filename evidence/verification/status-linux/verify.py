"""Regrade Lightbox status actions, focus and appearance against SwiftUI."""
import argparse
import json
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "scripts/verify-status-motion.py").is_file())
MAC = runpy.run_path(str(ROOT / "scripts/verify-status-motion.py"))
require = MAC["require"]
TRIGGER, MENU, PANEL = "button/Capture", "menu/Capture", "dialog/Capture"
NEXT, DONE = "button/Next device", "button/Done"
PHOTO, SCAN, SKETCH = COMMANDS = ["menu item/" + name for name in MAC["COMMANDS"]]


def status(folder, report, baseline=False):
    require(report["os"].startswith("Ubuntu ") and report["machine"] == "aarch64"
            and report["input"] == "xdotool" and report["display"] == "Xvfb"
            and report["scale"] == 1 and "lvp_icd" in report["driver"], "host")
    require(re.fullmatch("[a-f0-9]{64}", report["sha256"]), "binary")
    require(report["ownerMatches"] and report["removed"] and report["ownerClosed"], "item owner")
    require(report["registeredAgain"] == (not baseline), "replacement registration")
    require(report["appearance"] == (1 if folder.name == "dark" else 2), "portal appearance")
    require(report["properties"] == dict(Id="Capture", Category="ApplicationStatus", Title="Capture",
                                          Status="Active", IconName="applications-graphics",
                                          ItemIsMenu=False, Menu="/NO_DBUSMENU"), "properties")
    require((folder / "fallback.tsv").read_text().splitlines() == ["window-only\tScanner\tStandard\t0"],
            "missing fallback")
    calls = ["Activate", "Activate", "ContextMenu"]
    if baseline:
        calls += ["Activate"] * 2
    else:
        require(report["minimized"] and report["restored"], "owner activation")
        calls = (calls + ["SecondaryActivate", "Activate"]) * 2 + ["Activate"] * 7
    require(report["calls"] == calls, "activation sequence", report["calls"])
    actions = ["registered\tScanner\tStandard\t0"]
    if baseline:
        actions += [f"device\t{device}\tStandard\t0" for device in ("Offline", "Scanner")]
        actions += ["Field record\tScanner\tStandard\t1"]
    else:
        actions += ["style\tScanner\tStandard\t0"] * 2
        actions += [f"Field record\tScanner\tStandard\t{n}" for n in (1, 2, 3)]
        actions += [f"device\t{device}\tStandard\t3" for device in ("Offline", "Scanner")]
        actions += ["Field record\tScanner\tStandard\t4"]
    require((folder / "actions.tsv").read_text().splitlines() == actions, "command callbacks")


def focus(report, baseline):
    states = report["states"]
    trigger = states["rest"][TRIGGER][:4]
    x, y, width, height = trigger
    require(height == 28 and y == 12 and 485 < x < 520 and width > 60, "Capture bounds")

    def check(stage, tree, target, enabled=True):
        require(tree[TRIGGER][:4] == trigger, stage, "anchor moved")
        require([k for k, data in tree.items() if data[4]] == [target], stage, "focus", tree)
        visible = {TRIGGER}
        if target in (MENU, SCAN):
            visible.update((MENU, *COMMANDS))
            left, top, w, h = tree[MENU][:4]
            require((left, top, h) == (x, y + height + 4, 82), stage, "menu placement")
            for i, command in enumerate(COMMANDS):
                row = tree[command]
                require(row[:4] == [x + 5, top + 5 + i * 24, w - 10, 24], stage, "row", row)
                require(row[-1] == (command == SCAN and enabled), stage, "provider", command)
        elif target in (NEXT, DONE):
            visible.update((PANEL, NEXT, DONE))
            require(tree[PANEL][:4] == [384, 53, 288, 162], stage, "panel bounds")
        require(set(tree) == visible, stage, "visible", tree)

    for key, target in zip(("fallbackStart", "fallback", "fallbackExit"), (TRIGGER, MENU, TRIGGER)):
        check(key, report[key], target)
    order = ["rest", "menu-cold", "menu-ready", "menu-open", "skip", "menu-escape",
             "menu-context", "menu-exit"]
    if not baseline:
        order += ["menu-secondary", "menu-toggle", "switch", "panel-cold", "panel-ready",
                  "panel-open", "done", "wrap", "reverse", "panel-escape", "panel-context",
                  "panel-exit", "panel-secondary", "panel-toggle", "interrupt", "panel-atspi",
                  "done-atspi", "outside-open", "outside", "restore", "restore-exit", "switch-back",
                  "menu-atspi", "scan-atspi", "keyboard", "down", "enter", "pointer", "held",
                  "miss", "miss-exit", "again", "armed", "import"]
    order += ["replace", "old-command", "offline", "scanner", "stale"]
    if not baseline:
        order += ["fresh", "fresh-armed", "fresh-import"]
    order += ["finished", "closing"]
    require(list(states) == order, "missing or reordered state")
    for stage, tree in states.items():
        target = TRIGGER
        if stage in ("menu-cold", "menu-open", "menu-context", "menu-secondary", "menu-atspi",
                     "keyboard", "pointer", "miss", "again", "replace", "closing", "fresh"):
            target = MENU
        elif stage in ("skip", "down", "held", "armed", "old-command", "fresh-armed"):
            target = SCAN
        elif stage in ("offline", "scanner"):
            target = SCAN if baseline else MENU
        elif stage == "stale":
            target = TRIGGER if baseline else MENU
        elif stage in ("panel-cold", "panel-open", "panel-context", "panel-secondary", "panel-atspi",
                       "outside-open", "restore", "wrap"):
            target = NEXT
        elif stage in ("done", "reverse"):
            target = DONE
        check(stage, tree, target, stage != "offline" or baseline)
    print(len(states), "AT-SPI snapshots, menu selection", states["skip"][SCAN][:4])


def frame(folder, name):
    with Image.open(folder / (name + ".png")) as image:
        require(image.size == (336, 200) and image.mode == "RGB", name, "crop")
        return np.asarray(image)


def appearance(folder, report, baseline):
    # Backdrops differ. Compare geometry and selected pixels, including a
    # genuine held command. The SwiftUI driver verifies the full reference.
    states = report["states"]
    left, top, w, h = states["skip"][SCAN][:4]
    left -= 344
    top -= 44
    bounds = (left, top, w, h)
    require(abs(w - 119) <= 8 and h == 24, "SwiftUI row size", bounds)
    for name in ["menu-open", "skip"] + ([] if baseline else ["held"]):
        rgb = frame(folder, name)[:84].astype(int)
        y, x = np.where((rgb[:, :, 2] - rgb[:, :, 0] > 140) & (rgb[:, :, 2] > 210))
        if name == "menu-open":
            require(len(x) < 50, "unexpected selection")
        else:
            require(len(x) > .7 * w * h and
                    (x.min(), y.min(), np.ptp(x) + 1, np.ptp(y) + 1) == bounds,
                    name, "selection outside the enabled command")
    if baseline:
        return
    idle = frame(folder, "rest")
    panel = frame(folder, "panel-open")
    menu = frame(folder, "menu-open")
    # The same blue board remains visible, including a faint panel shadow.
    background = idle[179:198, 230:300].astype(int)
    require(np.all(background == [20, 51, 71]) and
            abs(background - panel[179:198, 230:300]).max() <= 5, "backdrop moved")
    means = [round(float(area.mean())) for area in (menu[29:52, 171:285], panel[55:112, 78:244])]
    require((means[0] < 110 and means[1] < 95) if report["appearance"] == 1
            else (means[0] > 130 and means[1] > 175), "appearance", means)
    print(folder.name, "menu and panel interior RGB means", means)


def samples(folder, report):
    with Image.open(folder / "samples.png") as image:
        require(image.size == (84 * 50, sum(map(len, report["times"].values()))), "frame count")
        raw = np.asarray(image).reshape(-1, 50, 84, 3).astype(np.float32)
    results = {}
    cursor = 0
    reference = None
    for label, times in report["times"].items():
        show_menu = label.startswith("menu") or label == "keyboard"
        series = raw[cursor:cursor+len(times)]
        cursor += len(times)
        require(times[0] == 0 and times[-1] >= 570 and np.all(np.diff(times) > 0), label, "clock")
        # Fixed coordinates contain just the interior and avoid rounded edges.
        roi = (slice(6, 18), slice(43, 68)) if show_menu else (slice(9, 38), slice(15, 76))
        frames = series[:, roi[0], roi[1]]
        start = frames[0]
        target = frames[-1]
        if label == "interrupt":
            require(reference is not None, "missing open panel")
            target = reference
        elif label == "panel-open":
            reference = target
        if label.endswith(("-open", "-context")):
            end = frame(folder, label)[2::4, 2::4]
            require(np.array_equal(end, series[-1]), label, "pixels disagree with sample")
        delta = target - start
        require(abs(delta).mean() > 8, label, "invisible change")
        signal = ((frames - start) * delta).sum(axis=(1, 2, 3)) / (delta * delta).sum()
        if label == "interrupt":
            require(80 < report["interruptMs"] < 138 and signal[-1] < .08
                    and .05 < signal.max() < .95, label, signal)
            results[label] = round(float(signal.max()), 3)
            continue
        t = np.asarray(times)
        require(signal[0] < .06 and signal[-1] > .94, label, "missing endpoint")
        first = float(t[signal >= .1][0])
        last = float(t[signal >= .9][0])
        middle = int(np.count_nonzero((signal >= .1) & (signal < .9)))
        results[label] = [round(last), round(last - first), middle]
    return results


def motion(stats, baseline):
    stages = ["menu-cold", "menu-open", "menu-escape", "menu-context", "menu-exit"]
    if not baseline:
        stages += ["panel-cold", "panel-open", "panel-escape", "panel-context", "panel-exit",
                   "interrupt", "keyboard"]
    require(list(stats) == stages, "missing or reordered motion")
    for stage in ("menu-open", "menu-context"):
        t90, span, middle = stats[stage]
        if baseline:
            require(t90 > 130 and middle > 1 and span > 25, "expected old reveal", stage)
        else:
            require(0 < t90 < 135 and span == middle == 0, stage, "expected prompt menu")
    for stage in ("menu-escape", "menu-exit"):
        require(stats[stage][1:] == [0, 0], "command exit", stage)
    if not baseline:
        for stage in ("panel-open", "panel-context", "panel-escape", "panel-exit", "keyboard"):
            t90, span, middle = stats[stage]
            require(t90 < 360 and 25 <= span <= 250 and middle >= 1, "missing reveal", stage)


def check(folder, baseline=False):
    report = json.loads((folder / "events.json").read_text())
    stats = samples(folder, report)
    print(folder.name, stats)
    status(folder, report, baseline)
    focus(report, baseline)
    appearance(folder, report, baseline)
    motion(stats, baseline)
    return report["sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=HERE)
    root = parser.parse_args().root
    for name in ("swiftui-menu", "swiftui-panel"):
        MAC["check"](MAC["ARCHIVE"] / name)
    first = check(root / "light")
    second = check(root / "dark")
    require(first == second, "different builds")
    if root == HERE:
        require(check(root / "before", baseline=True) != first, "baseline executable")


if __name__ == "__main__":
    main()
