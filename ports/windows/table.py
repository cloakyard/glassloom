"""Use a real foreground HWND and read the same UI Automation table across a sort."""
import argparse
from contextlib import nullcontext
from pathlib import Path
import sys
import time

import comtypes.client
from appearance import dark_apps
from desktop import desktop

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from table_replay import (COLUMNS, EDITS, GROUPS, POSITIONS, column_frame, position_frame,
                          record, steps, verify_columns, verify_positions)


def replay(exe, out, *, study=None):
    ui = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
    with desktop(exe, out, arguments=["--study"]) as (capture, key, click, pointer, _):
        hwnd = None
        history = []
        edits = []
        groups = []
        actions = dict([*steps(EDITS), *steps(GROUPS)])
        sequence = steps(study) if study else [*steps(), *actions.items()]
        for name, args in sequence:
            if args and args[0] == "invoke":
                commands = root.FindAll(ui.TreeScope_Descendants, menus)
                item = next(n for n in (commands.GetElement(i) for i in range(commands.Length))
                            if n.CurrentName == args[1])
                assert item.CurrentIsEnabled
                pattern = item.GetCurrentPattern(ui.UIA_InvokePatternId)
                pattern.QueryInterface(ui.IUIAutomationInvokePattern).Invoke()
            elif args and args[0] == "hold":
                x, y, u, v = map(int, args[1:])
                pointer(hwnd, x, y, 2)
                pointer(hwnd, u, v, 0)
                time.sleep(1.1)
            elif args and args[0] in ("release", "cancel-release"):
                if args[0] == "cancel-release":
                    key(hwnd, 0x1B)
                pointer(hwnd, *map(int, args[1:]), 4)
            elif len(args) == 1:
                *mods, press = args[0].split("-")
                code = {"left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28, "f10": 0x79,
                        "f6": 0x75, "escape": 0x1B, "enter": 0x0D, "home": 0x24, "tab": 9,
                        "f2": 0x71, ".": 0xBE, **{str(n): 0x30 + n for n in range(10)}}[press]
                key(hwnd, code, shift="shift" in mods, alt="alt" in mods)
            elif len(args) == 2:
                click(hwnd, *map(int, args))
            elif args and args[0] == "right-click":
                x, y = map(int, args[1:])
                pointer(hwnd, x, y, 8)
                pointer(hwnd, x, y, 16)
            elif len(args) in (4, 5):
                x, y, u, v = map(int, args[-4:])
                pointer(hwnd, x, y, 2)
                try:
                    pointer(hwnd, (x + u) // 2, (y + v) // 2, 0)
                    pointer(hwnd, u, v, 0)
                    if args[0] == "cancel-drag":
                        key(hwnd, 0x1B)
                finally:
                    pointer(hwnd, u, v, 4)
            current = capture(name, "Glass table", 1, witness_pixels=[((8, 8), (56, 143, 163))])
            if hwnd is None:
                hwnd = current
                root = client.ElementFromHandle(hwnd)
                condition = client.CreatePropertyCondition(ui.UIA_NamePropertyId, "Releases")
                menus = client.CreatePropertyCondition(ui.UIA_ControlTypePropertyId, 50011)
                table = root.FindFirst(ui.TreeScope_Descendants, condition)
            assert current == hwnd
            if study:
                read = column_frame if study == COLUMNS else position_frame
                frame = read((out / "app.log").read_text().splitlines(), name)
                focused = client.GetFocusedElement()
                frame["focus"] = focused.CurrentName if focused else None
                history.append(frame)
                continue
            details = {}
            if name in actions:
                # The title bar exposes a System menu item even with the
                # popup closed. Inspect only the client area's commands.
                items = root.FindAll(ui.TreeScope_Descendants, menus)
                labels = [items.GetElement(i).CurrentName for i in range(items.Length)]
                details["menu"] = [label for label in labels if label != "System"]
                if name.startswith("command-") and details["menu"]:
                    details["enabled"] = [bool(items.GetElement(i).CurrentIsEnabled)
                                          for i, label in enumerate(labels) if label != "System"]
                # The popup can replace the UIA peer. Resolve Releases afresh
                # before querying it and record whether it is still exposed.
                table = root.FindFirst(ui.TreeScope_Descendants, condition)
                if not table and details["menu"]:
                    record(out, groups if name.startswith('group-') else edits, name, edit=True, nodes=[], **details)
                    continue
            assert table, f"Missing table at {name}"
            rows = table.FindAll(ui.TreeScope_Children, client.CreateTrueCondition())
            labels = []
            for index in range(rows.Length):
                node = rows.GetElement(index)
                rect = node.CurrentBoundingRectangle
                labels.append(dict(label=node.CurrentName, width=rect.right - rect.left))
                if name == "next" and node.CurrentName == "Cascade":
                    selected = node
            if name in ("next", "numeric", "reverse", "restored"):
                details["retained"] = [selected.CurrentName,
                                       selected.CurrentBoundingRectangle.top - table.CurrentBoundingRectangle.top]
            target = groups if name.startswith('group-') else edits if name in actions else history
            record(out, target, name, edit=name in actions,
                   nodes=labels, role=table.CurrentControlType,
                   focused=bool(table.CurrentHasKeyboardFocus), **details)
        if study == COLUMNS:
            verify_columns(out, history)
        elif study == POSITIONS:
            verify_positions(out, history)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            replay(args.exe, args.out / theme)
            replay(args.exe, args.out / theme / "positions", study=POSITIONS)
            replay(args.exe, args.out / theme / "columns", study=COLUMNS)
