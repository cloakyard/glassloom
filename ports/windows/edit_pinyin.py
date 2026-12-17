"""Observe the active Simplified Chinese IME without changing the user's keyboard."""
import argparse
import ctypes
from ctypes import wintypes as w
import json
from pathlib import Path
import sys
import time

from desktop import desktop
from direction_access import TEXT, ROUTE
from field_provider import FieldProvider, UIA

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from candidate_panels import verify

user = ctypes.WinDLL("user32", use_last_error=True)
dwm = ctypes.WinDLL("dwmapi")
visit = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user.EnumWindows.argtypes = [visit, w.LPARAM]
user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
user.IsWindowVisible.argtypes = [w.HWND]
user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user.GetWindowThreadProcessId.restype = w.DWORD
user.GetKeyboardLayout.argtypes = [w.DWORD]
user.GetKeyboardLayout.restype = w.HANDLE
user.GetDpiForWindow.argtypes = [w.HWND]
dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]


def visible():
    # Ignore hidden and cloaked CoreWindows. Never query other window titles.
    windows = {}

    @visit
    def collect(hwnd, _):
        if not user.IsWindowVisible(hwnd):
            return True
        name = ctypes.create_unicode_buffer(256)
        user.GetClassNameW(hwnd, name, len(name))
        if not any(t in name.value.lower() for t in ("ime", "candidate", "corewindow", "tsf")):
            return True
        cloak = w.DWORD()
        if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloak), ctypes.sizeof(cloak)) == 0 and cloak.value:
            return True
        r = w.RECT()
        if user.GetWindowRect(hwnd, ctypes.byref(r)) and r.right > r.left and r.bottom > r.top:
            windows[hwnd] = dict(owner=name.value, bounds=[r.left, r.top, r.right-r.left, r.bottom-r.top])
        return True

    if not user.EnumWindows(collect, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return windows


def marked_bounds(field, start, mark):
    text = field.pattern().DocumentRange
    begin, end = UIA.TextPatternRangeEndpoint_Start, UIA.TextPatternRangeEndpoint_End
    text.MoveEndpointByRange(end, text, begin)
    assert text.MoveEndpointByUnit(begin, UIA.TextUnit_Character, start) == start
    assert text.MoveEndpointByUnit(end, UIA.TextUnit_Character, len(mark)) == len(mark)
    assert text.GetText(-1) == mark
    rect = list(text.GetBoundingRectangles())
    assert len(rect) == 4, rect
    return rect


def replay(example, folder, report):
    with desktop(example, folder, arguments=["--study", "--mixed"]) as (capture, key, click, *_):
        hwnd = capture("initial", "Trail notes", 1, witness_pixels=[((4, 4), (242, 244, 245))])
        for label, source, start, y in [("Trail name", TEXT, 3, 84), ("Route", ROUTE, 13, 146)]:
            click(hwnd, 210, y)
            thread = user.GetWindowThreadProcessId(hwnd, None)
            assert thread
            layout = user.GetKeyboardLayout(thread)
            assert layout
            # Check the layout of the example's UI thread, not Python's.
            if layout & 0xffff != 0x0804:
                report.update(status="unavailable", reason="Select Microsoft Pinyin in Chinese mode",
                              language=hex(layout & 0xffff))
                return
            field = FieldProvider(hwnd, label, None)
            field.select(start, source[start], 1)
            before = visible()
            for letter in "ZHONGGUO":
                key(hwnd, ord(letter))
            time.sleep(.5)
            marked = field.read()
            assert marked["focus"] == label, marked
            prefix, suffix = source[:start], source[start+1:]
            value = marked["value"]
            assert value.startswith(prefix) and value.endswith(suffix), marked
            mark = value[start:-len(suffix)]
            anchor = marked_bounds(field, start, mark)
            opened = visible()
            key(hwnd, 0x20, settle=.7)
            after = visible()
            committed = field.read()
            report["samples"].append(dict(
                field=label, start=start, mark=mark, anchor=anchor, scale=user.GetDpiForWindow(hwnd)/96,
                windows=[v for h, v in opened.items() if h not in before and h not in after],
                committed=committed["focus"] == label and committed["value"] == prefix + "中国" + suffix))
        report["status"] = "measured"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = dict(source="Microsoft Pinyin", status="incomplete", samples=[])
    try:
        replay(args.example, args.out, report)
    finally:
        (args.out / "pinyin.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
    if report["status"] == "unavailable":
        print("::warning::Pinyin was not tested -", report["reason"], report["language"])
    else:
        verify(report)
