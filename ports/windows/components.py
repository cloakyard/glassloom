"""Drive the public examples through real Windows pointer, keyboard and UI Automation input."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import time
import traceback

from appearance import dark_apps
from desktop import desktop

REFERENCE = Path(__file__).resolve().parents[2] / "reference/interaction"
CYCLES = {
    "collections": (
        ("initial", "center", "end", "leading", "restored"),
        [(44, 164), (152, 164), (372, 56), (372, 160)],
        "hit ",
    ),
    "adaptive": (
        [line.split()[0] for line in (REFERENCE / "adaptive.steps").read_text().splitlines()],
        [(292, 66), (152, 156), (432, 156), (396, 66)],
        "adaptive hit ",
    ),
    "paths": (
        ("standard", "offset", "reversed", "restored"),
        [(x, 260) for x in (32, 56, 104, 152, 208, 232, 280, 328)],
        "path hit ",
    ),
}


def cycle(exe, out, dark):
    stages, points, prefix = CYCLES[exe.stem]
    with desktop(exe, out, arguments=["--study"]) as (capture, key, click, _, _):
        hwnd = None
        for name in stages:
            if hwnd:
                key(hwnd, ord("C"))
            current = capture(name, "Glass " + exe.stem, 1,
                              witness_pixels=[((8, 8), (41 if dark else 240,) * 3)])
            assert not hwnd or hwnd == current
            hwnd = current
            for point in points:
                click(hwnd, *point)
    log = (out / "app.log").read_text().splitlines()
    hits = [s.removeprefix(prefix) for s in log if s.startswith(prefix)]
    (out / "hits.txt").write_text("\n".join(hits) + "\n")
    if exe.stem == "collections":
        built = {s.removeprefix("build ") for s in log if s.startswith("build ")}
        (out / "built.txt").write_text("\n".join(sorted(built)) + "\n")


class Ranges:
    """Keep the original COM elements across all redraws, including focus changes."""

    def __init__(self, hwnd, out, *names):
        import comtypes.client
        ui = comtypes.client.GetModule("UIAutomationCore.dll")
        self.client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
        root = self.client.ElementFromHandle(hwnd)
        self.out = out
        self.history = {}
        self.nodes = {}
        self.patterns = {}
        for name in names:
            condition = self.client.CreatePropertyCondition(ui.UIA_NamePropertyId, name)
            matches = root.FindAll(ui.TreeScope_Descendants, condition)
            assert matches.Length == 1, (name, matches.Length)
            node = matches.GetElement(0)
            self.nodes[name] = node
            self.patterns[name] = node.GetCurrentPattern(ui.UIA_RangeValuePatternId).QueryInterface(
                ui.IUIAutomationRangeValuePattern)

    def record(self, state):
        rows = {}
        for name, node in self.nodes.items():
            value = self.patterns[name]
            rect = node.CurrentBoundingRectangle
            rows[name] = dict(control_type=node.CurrentControlType, orientation=node.CurrentOrientation,
                              role=node.CurrentLocalizedControlType, size=[rect.right - rect.left, rect.bottom - rect.top],
                              focused=bool(node.CurrentHasKeyboardFocus), enabled=bool(node.CurrentIsEnabled),
                              read_only=bool(value.CurrentIsReadOnly), value=value.CurrentValue,
                              limits=[value.CurrentMinimum, value.CurrentMaximum, value.CurrentSmallChange])
        self.history[state] = rows
        (self.out / "ranges.json").write_text(json.dumps(self.history, indent=2) + "\n")

    def set(self, name, number):
        self.patterns[name].SetValue(number)
        time.sleep(.2)


def splits(exe, out, dark):
    with desktop(exe, out, arguments=["--study"]) as (capture, key, _, pointer, _):
        def frame(stage):
            return capture(stage, "Glass splits", 1, witness_pixels=[((8, 8), (30 if dark else 255,) * 3)])

        hwnd = frame("initial")
        ranges = Ranges(hwnd, out, "Column width", "Row height")
        ranges.record("initial")
        for line in (REFERENCE / "splits.steps").read_text().splitlines()[1:]:
            name, *coords = line.split()
            x, y, u, v = map(int, coords)
            pointer(hwnd, x, y, 2)
            try:
                pointer(hwnd, (x + u) // 2, (y + v) // 2, 0)
                pointer(hwnd, u, v, 0)
            finally:
                pointer(hwnd, u, v, 4)
            pointer(hwnd, 6, 8, 0)
            frame(name)
            ranges.record(name)
        for name, vk in [("up", 0x26), ("wrong-axis", 0x27), ("end", 0x23), ("home", 0x24),
                         ("tab", 9), ("left", 0x25), ("right", 0x27)]:
            key(hwnd, vk)
            frame(name)
            ranges.record(name)
        for name, label, value in [("ax-column", "Column width", 156), ("ax-row", "Row height", 120)]:
            ranges.set(label, value)
            frame(name)
            ranges.record(name)


def numeric(exe, out, dark):
    slider = exe.stem == "slider"
    label = "Glass strength" if slider else "Quantity"
    with desktop(exe, out) as (capture, key, click, pointer, _):
        def frame(stage):
            return capture(stage, "Glass " + exe.stem, 1, witness_pixels=[((8, 8), (56, 143, 163))])

        hwnd = frame("rest")
        ranges = Ranges(hwnd, out, label)
        ranges.record("rest")
        if slider:
            ranges.nodes[label].SetFocus()
            ranges.set(label, 68)
            frame("snap")
            ranges.record("snap")
            key(hwnd, 0x25)
            frame("left")
            ranges.record("left")
            ranges.set(label, 50)
        else:
            pointer(hwnd, 180, 94, 2)
            try:
                ranges.record("pressed")
            finally:
                pointer(hwnd, 180, 94, 4)
            ranges.record("released")
            click(hwnd, 180, 106)
            ranges.record("down")
            pointer(hwnd, 180, 94, 2)
            try:
                time.sleep(1.2)
            finally:
                pointer(hwnd, 180, 94, 4)
            frame("repeat-end")
            ranges.record("repeat-end")
            click(hwnd, 180, 94)
            ranges.record("blocked-high")
            pointer(hwnd, 180, 106, 2)
            try:
                pointer(hwnd, 230, 106, 0)
                time.sleep(.65)
            finally:
                pointer(hwnd, 230, 106, 4)
            ranges.record("outside")
            ranges.set(label, 11)
            ranges.record("snap")
            key(hwnd, 9)
            for state, vk in [("Up", 0x26), ("Down", 0x28), ("End", 0x23), ("Home", 0x24), ("blocked-low", 0x28)]:
                key(hwnd, vk)
                ranges.record(state)
            frame("minimum")
            ranges.set(label, 10)
        frame("restored")
        ranges.record("restored")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    errors = []
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            for example in (*CYCLES, "splits", "stepper", "slider"):
                print(theme, example, flush=True)
                replay = cycle if example in CYCLES else splits if example == "splits" else numeric
                try:
                    replay(args.bin / (example + ".exe"), args.out / example / theme, theme == "dark")
                except Exception:
                    errors.append((theme, example))
                    traceback.print_exc()
    if errors:
        raise RuntimeError(f"Failed native replays: {errors}")
