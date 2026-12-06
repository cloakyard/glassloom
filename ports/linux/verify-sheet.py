#!/usr/bin/env python3
"""Open and operate the running GPUI confirmation sheet over AT-SPI."""
import json
import sys
from atspi_fixture import Atspi, descendants, eventually, example_application

app = example_application(int(sys.argv[1]))


def find(name):
    return next((node for node in descendants(app) if node.get_name() == name), None)


def click(node):
    actions = node.get_action_iface()
    names = [actions.get_action_name(i) for i in range(actions.get_n_actions())]
    assert actions.do_action(names.index("click")), names


def status():
    for node in descendants(app):
        if node.get_role() == Atspi.Role.LABEL:
            text = node.get_text_iface()
            value = node.get_name() or (text and text.get_text(0, -1))
            if value:
                return value


step = sys.argv[2]
if step == "open":
    click(eventually(lambda: find("Map options"), "Missing opener"))
elif step == "reset":
    click(eventually(lambda: find("Reset"), "Missing confirmation action"))

opened = step not in ("escape", "reset")
expected = {"escape": "Reset 0 / Cancel 1", "reopen": "Reset 0 / Cancel 1",
            "reset": "Reset 1 / Cancel 1"}.get(step, "Reset 0 / Cancel 0")
eventually(lambda: status() == expected and bool(find("Reset")) == opened, "Unexpected sheet state")
if opened:
    dialog = find("Reset view?")
    assert dialog and dialog.get_role() == Atspi.Role.DIALOG
    assert find("Cancel") and find("Reset")
    background = find("Map options").get_action_iface()
    assert not background or background.get_n_actions() == 0
print(json.dumps(dict(open=opened, status=status(), dialog=dialog.get_name() if opened else None)))
