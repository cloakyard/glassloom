"""Replay the Linux column sequence on a foreground Win32 window at 96 DPI."""
import ctypes
import json
import sys
import time
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

import comtypes.client

from desktop import desktop
from touch_input import Finger

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from waypoints_replay import replay


def record(exe, out):
    ui = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetDpiForWindow.argtypes = [wintypes.HWND]
    history = {}
    with desktop(exe, out) as (capture, press, click, _, resize):
        def frame(stage):
            return capture(stage, "Waypoints", 1, witness_pixels=[((8, 8), (232, 237, 239))])

        hwnd = frame("opened")
        assert user.GetDpiForWindow(hwnd) == 96
        root = client.ElementFromHandle(hwnd)
        finger = Finger(hwnd)

        def size(width):
            rect = wintypes.RECT()
            if not user.GetClientRect(hwnd, ctypes.byref(rect)):
                raise ctypes.WinError(ctypes.get_last_error())
            if (width, 440) != (rect.right, rect.bottom):
                resize(hwnd, width-rect.right, 440-rect.bottom)
                time.sleep(.25)

        def key(name):
            vk = {"Left": 0x25, "Right": 0x27, "Escape": 0x1b}
            press(hwnd, vk[name] if name in vk else ord(name.upper()))

        @contextmanager
        def drag(start, end):
            finger.move(start, 140)
            try:
                finger.move(end, 140)
                with finger.stationary():
                    yield
            finally:
                finger.release()

        def tap(x, y):
            if y == 140:
                # A stationary finger does not initiate a splitter drag.
                click(hwnd, x, y)
            else:
                finger.move(x, y)
                finger.release()

        def ranges():
            # Reacquire the controls on every sample. Either provider may
            # disappear or be recreated as the window crosses a breakpoint.
            for name in ("Resize journals", "Resize pages"):
                condition = client.CreatePropertyCondition(ui.UIA_NamePropertyId, name)
                matches = root.FindAll(ui.TreeScope_Descendants, condition)
                assert matches.Length < 2, (name, matches.Length)
                if matches.Length:
                    node = matches.GetElement(0)
                    pattern = node.GetCurrentPattern(ui.UIA_RangeValuePatternId).QueryInterface(
                        ui.IUIAutomationRangeValuePattern)
                    yield name, node, pattern

        def set_pages(value):
            pattern, = [p for name, _, p in ranges() if name == "Resize pages"]
            pattern.SetValue(value)
            time.sleep(.2)

        def sample(stage):
            assert frame(stage) == hwnd
            values = {}
            for name, node, pattern in ranges():
                value, low, high = pattern.CurrentValue, pattern.CurrentMinimum, pattern.CurrentMaximum
                # At the 612 px persistence checkpoint both columns have exactly
                # one valid width. The divider remains measurable but read-only.
                locked = stage == "constrained"
                assert low <= value <= high and (low == high) == locked, (stage, name, low, value, high)
                assert node.CurrentOrientation == 1 and bool(node.CurrentIsEnabled) != locked, (stage, name)
                assert pattern.CurrentSmallChange == 8 and bool(pattern.CurrentIsReadOnly) == locked, (stage, name)
                values[name] = [value, low, high]
            condition = client.CreatePropertyCondition(ui.UIA_ControlTypePropertyId, ui.UIA_ButtonControlTypeId)
            buttons = root.FindAll(ui.TreeScope_Descendants, condition)
            history[stage] = dict(values=values, focused=[client.GetFocusedElement().CurrentName],
                                  buttons=[buttons.GetElement(i).CurrentName for i in range(buttons.Length)])
            (out/"states.json").write_text(json.dumps(history, indent=2)+"\n")

        try:
            size(840)
            replay(size, key, drag, tap, set_pages, sample)
        finally:
            finger.cancel_all()


if __name__ == "__main__":
    record(Path(sys.argv[1]), Path(sys.argv[2]) / "1")
