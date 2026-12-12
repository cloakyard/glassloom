#!/usr/bin/env python3
"""Open and operate the running GPUI action menu over AT-SPI."""
import json
import sys
from atspi_fixture import Atspi, click_state, descendants, eventually, example_application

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


if sys.argv[2] == "open":
    trigger = eventually(lambda: find("Layers"), "Missing Layers button")
    assert status() == "None / 0", status()
    click(trigger)
    eventually(lambda: find("Soundings"), "Menu did not open")
    items = [find(name) for name in ("Depth contours", "Currents", "Soundings", "Reset view")]
    roles = [node.get_role_name() for node in items]
    assert all(node.get_role() == Atspi.Role.MENU_ITEM for node in items), roles
    states = [click_state(node) for node in items]
    flags = {key: [state[key] for state in states] for key in ("enabled", "sensitive", "actions")}
    print(json.dumps(dict(roles=roles, **flags, labels=[node.get_name() for node in items], status=status())))
else:
    item = eventually(lambda: find("Soundings"), "Missing Soundings command")
    click(item)
    eventually(lambda: status() == "Soundings / 1" and not find("Soundings"), "Selection failed to close menu")
    print(json.dumps(dict(status=status(), closed=True)))
