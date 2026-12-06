#!/usr/bin/env python3
"""Open and operate the running GPUI action menu over AT-SPI."""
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


if sys.argv[2] == "open":
    trigger = eventually(lambda: find("Layers"), "Missing Layers button")
    assert status() == "None / 0", status()
    click(trigger)
    eventually(lambda: find("Soundings"), "Menu did not open")
    items = [find(name) for name in ("Depth contours", "Currents", "Soundings", "Reset view")]
    roles = [node.get_role_name() for node in items]
    assert all(node.get_role() == Atspi.Role.MENU_ITEM for node in items), roles
    # AccessKit's AT-SPI adapter can report ENABLED even for disabled menu items.
    # Verify the actual commands and retain the exported flags in the receipt.
    enabled = [node.get_state_set().contains(Atspi.StateType.ENABLED) for node in items]
    actions = []
    for node in items:
        iface = node.get_action_iface()
        actions.append([iface.get_action_name(i) for i in range(iface.get_n_actions())] if iface else [])
    assert ["click" in names for names in actions] == [True, False, True, True], actions
    print(json.dumps(dict(roles=roles, enabled=enabled, actions=actions, labels=[node.get_name() for node in items], status=status())))
else:
    item = eventually(lambda: find("Soundings"), "Missing Soundings command")
    click(item)
    eventually(lambda: status() == "Soundings / 1" and not find("Soundings"), "Selection failed to close menu")
    print(json.dumps(dict(status=status(), closed=True)))
