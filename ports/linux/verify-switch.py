#!/usr/bin/env python3
"""Exercise the running GPUI switch through the desktop accessibility tree."""
import json
import sys
from atspi_fixture import Atspi, descendants, eventually, example_application

app = example_application(int(sys.argv[1]))
switch = eventually(lambda: next((n for n in descendants(app) if n.get_name() == "Soundings"), None),
                    "Switch missing from the accessibility tree")
role = switch.get_role_name()
# This AccessKit revision maps Switch to AT-SPI ToggleButton with PRESSED.
assert switch.get_role() == Atspi.Role.TOGGLE_BUTTON, role

def checked():
    return switch.get_state_set().contains(Atspi.StateType.PRESSED)

initial = sys.argv[2] == "on"
assert checked() == initial, (initial, checked())
actions = switch.get_action_iface()
names = [actions.get_action_name(i) for i in range(actions.get_n_actions())]
assert actions.do_action(names.index("click")), names
eventually(lambda: checked() != initial, "Switch never reported its new value")
print(json.dumps(dict(name=switch.get_name(), role=role, before=initial, after=checked()), indent=2))
