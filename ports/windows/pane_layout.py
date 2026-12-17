"""Check the public examples at 96 DPI with Win32 direct touch and UI Automation."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import sys
import time

import comtypes.client
from desktop import desktop
from touch_input import Finger

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from pane_replay import LIBRARY, PANEL, PREVIEW, TITLES, replay


def record(exe, phase, folder):
    example = exe.stem
    ui = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetDpiForWindow.argtypes = [wintypes.HWND]
    states = {}
    with desktop(exe, folder) as (capture, press, click, _, adjust):
        width = 720

        def frame(name, mirrored=False):
            if example == "splits":
                witness = ((8, 8), (35, 97, 125) if mirrored else (24, 41, 64))
            elif width < 325 and name != "dismiss":
                witness = ((9, 141), (243, 243, 245))
            else:
                witness = ((400 if mirrored and width >= 720 else 120, 141), (101, 87, 162))
            return capture(name, TITLES[example], 1, witness_pixels=[witness])

        hwnd = frame("ready")
        assert user.GetDpiForWindow(hwnd) == 96
        root = client.ElementFromHandle(hwnd)
        finger = Finger(hwnd)

        def resize(w, h):
            nonlocal width
            width = w
            rect = wintypes.RECT()
            if not user.GetClientRect(hwnd, ctypes.byref(rect)):
                raise ctypes.WinError(ctypes.get_last_error())
            adjust(hwnd, w-rect.right, h-rect.bottom)
            time.sleep(.25)

        @contextmanager
        def drag(x, y, end_x, end_y):
            finger.move(x, y)
            try:
                finger.move(end_x, end_y)
                with finger.stationary():
                    yield
            finally:
                finger.release()

        def key(name):
            codes = {"Left": 0x25, "Down": 0x28, "Escape": 0x1b}
            press(hwnd, ord(name.upper()) if len(name) == 1 else codes[name])

        def sample(name, mirrored):
            assert frame(name, mirrored) == hwnd
            values = {}
            for label in (LIBRARY, PREVIEW, PANEL):
                match = client.CreatePropertyCondition(ui.UIA_NamePropertyId, label)
                nodes = root.FindAll(ui.TreeScope_Descendants, match)
                if not nodes.Length:
                    continue
                assert nodes.Length == 1
                node = nodes.GetElement(0)
                assert node.CurrentOrientation == (2 if label == PREVIEW else 1)
                v = node.GetCurrentPattern(ui.UIA_RangeValuePatternId).QueryInterface(ui.IUIAutomationRangeValuePattern)
                values[label] = [v.CurrentValue, v.CurrentMinimum, v.CurrentMaximum]
            states[name] = dict(values=values, focused=[client.GetFocusedElement().CurrentName])
            (folder/"states.json").write_text(json.dumps(states, indent=2)+"\n")

        try:
            replay(example, phase, drag=drag, resize=resize, key=key,
                   click=lambda x, y: click(hwnd, x, y), sample=sample)
        finally:
            finger.cancel_all()


if __name__ == "__main__":
    record(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
