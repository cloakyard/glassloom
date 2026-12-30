"""Regrade Windows Lightbox menu and panel appearances and notification input."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MAC = runpy.run_path(str(ROOT / "scripts/verify-status-motion.py"))
require = MAC["require"]
COMMANDS = MAC["COMMANDS"]


def compact(raw, out):
    out.mkdir()
    report = json.loads((raw / "run.json").read_bytes())
    report["actions"] = (raw / "actions.tsv").read_text(encoding="utf-8-sig").splitlines()
    (out / "events.json").write_text(json.dumps(report, indent=2) + "\n")
    # The capture stores a timestamp and each BGRA grid XORed against
    # its predecessor. Store decoded RGB rows for straightforward replay.
    data = np.fromfile(raw / "motion.bin", dtype=[("t", "<f8"), ("b", "u1", (84 * 50, 4))])
    rgb = np.bitwise_xor.accumulate(data["b"][:, :, 2::-1], axis=0)
    Image.fromarray(rgb).save(out / "samples.png")
    (out / "times.json").write_text(json.dumps(data["t"].tolist()) + "\n")
    for source in raw.glob("*.bgra"):
        image = np.fromfile(source, dtype=np.uint8).reshape(200, 336, 4)
        Image.fromarray(image[:, :, 2::-1]).save(out / (source.stem + ".png"))


def expected(before):
    # Coordinates are relative to the 336 x 200 crop below the toolbar.
    button = "ControlType.Button"
    closed = {"Capture": [button, True, True, 172, -20, 74, 28]}
    panel = {"Capture": [button, True, False, 172, -20, 74, 28],
             "Next device": [button, True, True, 62, 135, 92, 24],
             "Done": [button, True, False, 259, 135, 55, 24]}

    def menu(selected):
        controls = {"Capture": ["ControlType.Menu", True, not selected, 172, 12, 123, 82]}
        for i, label in enumerate(COMMANDS):
            controls[label] = ["ControlType.MenuItem", i == 1, i == 1 and selected,
                               177, 17 + i * 24, 113, 24]
        return controls

    normal, scan = menu(False), menu(True)
    states = {"rest": closed, "menu-down": None, "menu-up": None, "menu-open": normal,
              "skip-key": None, "skip": scan, "escape-key": None, "escape": closed,
              "menu-right-down": None, "menu-right-up": None, "menu-right-open": normal,
              "hover": scan, "disabled": normal, "dismiss-key": None, "dismiss": closed,
              "panel-rest": closed, "panel-down": None, "panel-up": None, "panel-open": panel,
              "panel-escape-key": None, "panel-escape": closed, "panel-right-down": None,
              "panel-right-up": None, "panel-right-open": panel, "panel-dismiss-key": None,
              "panel-dismiss": closed}
    if not before:
        states.update({"shortcut-key": None, "shortcut": normal, "shortcut-escape-key": None,
                       "shortcut-escape": closed})
    states.update({"unregistered": None, "reregistered": None, "replacement": normal,
                   "miss-armed": normal, "miss-released": normal, "dragged": scan,
                   "dropped": closed, "minimized": None, "restored": normal,
                   "restore-skip": scan, "imported": closed, "removed": None})
    return states


def check(directory, before=False):
    report = json.loads((directory / "events.json").read_bytes())
    require(report["arch"] == "ARM64" and report["dpi"] == 96
            and len(report["binary"]) == 64, "unexpected host")
    require(report["actions"] == ["registered\tScanner\tStandard\t0",
                                  "style\tScanner\tStandard\t0", "style\tScanner\tStandard\t0",
                                  "Field record\tScanner\tStandard\t1",
                                  "Field record\tScanner\tStandard\t2"], "action order")
    states = expected(before)
    events = report["steps"]
    require([e["step"] for e in events] == list(states), "input order")
    for e in events:
        require(e.get("controls") == states[e["step"]], "UIA state", e)
    at = {e["step"]: e["ms"] for e in events}
    times = np.array(json.loads((directory / "times.json").read_bytes()))
    require(np.all(np.diff(list(at.values())) > 0) and np.all(np.diff(times) > 0)
            and times[0] < at["rest"] and times[-1] < at["removed"], "clock")
    with Image.open(directory / "samples.png") as image:
        require(image.mode == "RGB" and image.size == (4200, len(times)), "sample dimensions")
        grid = np.asarray(image).reshape(-1, 50, 84, 3)

    def index(step):
        return np.searchsorted(times, at[step]) - 1

    # Verify actual row pixels against the UIA focus rectangle. Stay inside
    # the menu to exclude the matching blue in Lightbox's sample illustration.
    for name in ("rest", "menu-open", "skip", "escape", "menu-right-open", "hover", "disabled",
                 "panel-rest", "panel-open", "panel-right-open", "miss-armed", "dragged", "restored",
                 *(() if before else ("shortcut",))):
        with Image.open(directory / (name + ".png")) as image:
            require(image.size == (336, 200) and image.mode == "RGB", name, "crop")
            pixels = np.asarray(image, dtype=int)
        require(np.array_equal(pixels[::4, ::4], grid[index(name)]), name, "wrong frame")
        box = pixels[12:94, 172:295]
        y, x = np.where((box[:, :, 2] - box[:, :, 0] > 70) & (box[:, :, 2] > 160))
        if name in ("skip", "hover", "dragged"):
            require(len(x) and (x.min(), y.min(), x.max(), y.max()) == (5, 29, 117, 52),
                    name, "visible selection differs from UIA")
        else:
            require(not len(x), name, "unexpected selection")

    def transition(start, stop, panel, animated, down=None):
        samples = (grid[:, 8:43, 14:80] if panel else grid[:, 8:22, 45:72]).astype(float)
        base = samples[index(start)]
        delta = samples[index(stop)] - base
        require(abs(delta).mean() > 2, start, "no visible change")
        signal = ((samples - base) * delta).sum(axis=(1, 2, 3)) / (delta * delta).sum()
        if down:
            duration = at[start] - at[down]
            require((36 <= duration < 170 if "right" in down else duration >= 300), down, "hold")
            hold = signal[(times >= at[down]) & (times < at[start])]
            require(len(hold) >= 2 and abs(hold).max() < .08, down, "opened before release")
        mask = (times >= at[start]) & (times < at[stop])
        t, v = times[mask] - at[start], signal[mask]
        require(len(v) >= 4 and .95 < v[-1] < 1.05, start, "incomplete")
        middle = len(np.unique(np.round(100 * v[(v > .1) & (v < .9)])))
        require(middle >= 3 if animated else middle == 0, start, "intermediate levels", middle)
        end = t[v >= .9][0]
        return dict(ms90=round(float(end)), span=round(float(end - t[v >= .1][0])), middle=middle)

    result = {}
    for kind, close in (("menu", "escape"), ("menu-right", "dismiss"),
                        ("panel", "panel-escape"), ("panel-right", "panel-dismiss")):
        panel = kind.startswith("panel")
        result[kind] = transition(kind + "-up", kind + "-open", panel, panel or before, kind + "-down")
        result[close] = transition(close + "-key", close, panel, panel)
    if not before:
        result["shortcut"] = transition("shortcut-key", "shortcut", False, True)
    return result


def grade():
    saved = json.loads((HERE / "results.json").read_bytes())
    results = {kind: MAC["check"](MAC["ARCHIVE"] / kind)
               for kind in ("swiftui-menu", "swiftui-panel")}
    for label in ("before", "current"):
        results[label] = check(HERE / label, before=label == "before")
    require(results == saved, "measurements changed")
    for key in ("menu", "menu-right"):
        require(results["current"][key]["ms90"] < results["before"][key]["ms90"],
                key, "no improvement")
    print("Verified Windows notification input, keyboard, drag, registration recovery and restore.")
    print("Menu release to 90% in ms", [results["current"][k]["ms90"] for k in ("menu", "menu-right")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact", nargs=2, type=Path, metavar=("RAW", "OUTPUT"))
    args = parser.parse_args()
    if args.compact:
        compact(*args.compact)
        print(check(args.compact[1]))
    else:
        grade()
