"""Replay Link and Label in the shared button_sizes example on an owned Windows desktop."""
import argparse
from contextlib import contextmanager, nullcontext
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import winreg

from comtypes import COMError
from field_provider import UIA
import comtypes.client
from desktop import desktop


@contextmanager
def dark_apps():
    path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    name = "AppsUseLightTheme"
    def notify():
        send = ctypes.windll.user32.SendMessageTimeoutW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR,
                         wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        send(0xffff, 0x1a, 0, "ImmersiveColorSet", 2, 1500, None)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            previous = winreg.QueryValueEx(key, name)
        except FileNotFoundError:
            previous = None
        try:
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
            notify()
            yield
        finally:
            if previous is None:
                winreg.DeleteValue(key, name)
            else:
                winreg.SetValueEx(key, name, 0, previous[1], previous[0])
            notify()
            try:
                restored = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                restored = None
            assert restored == previous


def replay(executable, output):
    title = "Glass button sizes"
    with desktop(executable, output, arguments=["--links"], inspect_controls=True) as (capture, key, click, mouse, _):
        hwnd = capture("rest", title, 1)
        client = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        root = client.ElementFromHandle(hwnd)
        condition = client.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_HyperlinkControlTypeId)
        def link():
            nodes = root.FindAll(UIA.TreeScope_Descendants, condition)
            assert nodes.Length == 1, nodes.Length
            return nodes.GetElement(0)

        def invoke_pattern():
            return link().GetCurrentPattern(UIA.UIA_InvokePatternId).QueryInterface(UIA.IUIAutomationInvokePattern)

        snapshots = []
        def snap(name, *, captured=False, cached_invoke=None):
            if not captured:
                assert capture(name, title, 1) == hwnd
            current = link()
            opens = [line.removeprefix("link opened ") for line in (output / "app.log").read_text().splitlines()
                     if line.startswith("link opened ")]
            value = current.GetCurrentPattern(UIA.UIA_ValuePatternId).QueryInterface(UIA.IUIAutomationValuePattern)
            snapshots.append(dict(name=name, opens=opens, runtime_id=list(current.GetRuntimeId()),
                                  destination=value.CurrentValue, read_only=bool(value.CurrentIsReadOnly),
                                  invoke=bool(current.GetCurrentPropertyValue(UIA.UIA_IsInvokePatternAvailablePropertyId)),
                                  cached_invoke=cached_invoke))
            (output / "links.json").write_text(json.dumps(snapshots, indent=2) + "\n")

        snap("rest", captured=True)
        mouse(hwnd, 198, 50, 0)
        snap("hover")
        for reenter in (False, True):
            mouse(hwnd, 198, 50, 2)
            try:
                if not reenter:
                    snap("held")
                mouse(hwnd, 268, 50, 0)
                if reenter:
                    mouse(hwnd, 198, 50, 0)
                    snap("back")
                else:
                    snap("outside")
            finally:
                mouse(hwnd, 198 if reenter else 268, 50, 4)
            snap("release" if reenter else "cancel")
        click(hwnd, 220, 50)
        snap("beyond")
        for y in (120, 190, 260):
            click(hwnd, 180, y)
        snap("labels")
        cached = invoke_pattern()
        cached.Invoke()
        snap("first-ax")
        key(hwnd, 0x09)
        snap("focus")
        key(hwnd, 0x20)
        snap("space")
        key(hwnd, 0x0d)
        snap("return")
        key(hwnd, ord("2"))
        snap("disabled")
        try:
            cached.Invoke()
            outcome = "returned"
        except COMError as error:
            outcome = f"0x{error.hresult & 0xffffffff:08x}"
        snap("disabled-ax", cached_invoke=outcome)
        click(hwnd, 198, 50)
        snap("disabled-click")
        key(hwnd, 0x20)
        snap("disabled-space")
        click(hwnd, 12, 320)
        key(hwnd, ord("7"))
        snap("changed")
        cached.Invoke()
        snap("changed-ax")
        click(hwnd, 198, 50)
        snap("reopened")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dark", action="store_true", help="temporarily select dark apps and restore on exit")
    args = parser.parse_args()
    with dark_apps() if args.dark else nullcontext():
        replay(args.executable, args.output)
