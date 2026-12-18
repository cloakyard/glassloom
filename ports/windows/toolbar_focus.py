"""Read UI Automation after keyboard-triggered pane and command changes."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys

import comtypes.client
from appearance import dark_apps
from desktop import desktop
from field_provider import FieldProvider

keys = {**{letter: ord(letter.upper()) for letter in "lakeg"}, "up": 0x26, "tab": 0x09, "left": 0x25, "enter": 0x0d, "escape": 0x1b,
        "space": 0x20, "down": 0x28, "right": 0x27, **{f"f{i}": 0x6f + i for i in range(1, 10)}}
captions = "--captions" in sys.argv[3:]
study = next((s for s in ("search", "direction", "bidi", "captions") if f"--{s}" in sys.argv[3:]), "focus")
steps = Path(__file__).parents[1] / f"toolbar_{study}.steps"
mode = "--caption-study" if captions else f"--{study}-study"
ui = comtypes.client.GetModule("UIAutomationCore.dll")
client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)


def controls(hwnd):
    root = client.ElementFromHandle(hwnd)
    # Limit the query to the example's own controls. Standard system buttons
    # and the system menu belong to the nonclient frame.
    rows = []
    nodes = root.FindAll(ui.TreeScope_Descendants, client.CreateTrueCondition())
    for i in range(nodes.Length):
        node = nodes.GetElement(i)
        role = {50013: "radio button", 50007: "list item", 50004: "entry", 50020: "text", 50000: "button", 50011: "menu item", 50009: "menu"}.get(node.CurrentControlType)
        if role and node.CurrentName not in ("Close", "Minimize", "Maximize", "Restore", "System"):
            rows.append(dict(label=node.CurrentName, role=role, enabled=bool(node.CurrentIsEnabled),
                             focused=bool(node.CurrentHasKeyboardFocus)))
            if role in ("radio button", "list item"):
                rows[-1]["chosen"] = bool(node.GetCurrentPropertyValue(ui.UIA_SelectionItemIsSelectedPropertyId))
    return rows


for theme in ("light", "dark"):
    out = Path(sys.argv[2]) / theme / study
    color = (36, 36, 38) if theme == "dark" else (255, 255, 255)
    with dark_apps() if theme == "dark" else nullcontext():
        with desktop(Path(sys.argv[1]), out, arguments=[mode]) as (capture, key, click, pointer, _):
            history = []
            for line in steps.read_text().splitlines():
                step, *args = line.split(":")
                if step.startswith("act-"):
                    label = {"act-all": "All", "act-lake": "Lake"}[step]
                    role = ui.UIA_RadioButtonControlTypeId if step == "act-all" else ui.UIA_ListItemControlTypeId
                    query = client.CreateAndCondition(client.CreatePropertyCondition(ui.UIA_NamePropertyId, label),
                                                      client.CreatePropertyCondition(ui.UIA_ControlTypePropertyId, role))
                    node = client.ElementFromHandle(hwnd).FindFirst(ui.TreeScope_Descendants, query)
                    node.GetCurrentPattern(ui.UIA_SelectionItemPatternId).QueryInterface(
                        ui.IUIAutomationSelectionItemPattern).Select()
                elif len(args) == 2:
                    click(hwnd, *map(int, args))
                elif args and args[0].startswith("ctrl-"):
                    key(hwnd, {"ctrl-pageup": 0x21, "ctrl-pagedown": 0x22}[args[0]], ctrl=True)
                elif args and args[0].startswith("shift-"):
                    key(hwnd, keys[args[0].removeprefix("shift-")], shift=True)
                elif args:
                    key(hwnd, keys[args[0]])
                witness = (600, 200) if study == "search" else (8, 230 if study != "focus" else 150)
                hwnd = capture(step, "Adaptive toolbar", 1, witness_pixels=[(witness, color)])
                if study == "search" and step == "start":
                    # The last click of the previous theme lands on row one.
                    # Park outside the popup before any keyboard suggestions.
                    pointer(hwnd, 600, 200, 0)
                row = dict(step=step, controls=controls(hwnd))
                if study == "search" and step != "all":  # The open menu owns the UIA subtree.
                    row["editor"] = FieldProvider(hwnd, "Find places", None).read()
                history.append(row)
                (out / "tree.json").write_text(json.dumps(history, indent=2) + "\n")
