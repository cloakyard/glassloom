#!/usr/bin/env python3
"""Adjust the gap six times or reset it once using accessibility actions."""
import argparse
import time

from atspi_fixture import Atspi, descendants, eventually, example_application

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("pid", type=int)
parser.add_argument("label", choices=("Decrease", "Increase", "Reset"))
args = parser.parse_args()
app = example_application(args.pid)
control = eventually(lambda: next((node for node in descendants(app)
    if node.get_role() == Atspi.Role.PUSH_BUTTON and node.get_name() == args.label), None),
    "Named toolbar button missing")
action = control.get_action_iface()
names = [action.get_action_name(i) for i in range(action.get_n_actions())]
for _ in range(1 if args.label == "Reset" else 6):
    assert action.do_action(names.index("click")), names
    time.sleep(.10)
