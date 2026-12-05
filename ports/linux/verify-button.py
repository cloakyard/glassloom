#!/usr/bin/env python3
"""Invoke the example's button over AT-SPI and read back its action counter."""
import argparse
import json
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi


def descendants(node):
    yield node
    for i in range(node.get_child_count()):
        child = node.get_child_at_index(i)
        if child:
            yield from descendants(child)


def eventually(read, description):
    for _ in range(60):
        value = read()
        if value:
            return value
        time.sleep(0.2)
    raise RuntimeError(description)


def verify(pid):
    desktop = Atspi.get_desktop(0)

    def app():
        for i in range(desktop.get_child_count()):
            candidate = desktop.get_child_at_index(i)
            if candidate and candidate.get_process_id() == pid:
                return candidate

    window_app = eventually(app, "Example missing from desktop accessibility tree")

    def button():
        return next((node for node in descendants(window_app)
                     if node.get_role() == Atspi.Role.PUSH_BUTTON and node.get_name() == "Soundings"), None)

    def counter():
        for node in descendants(window_app):
            if node.get_role() == Atspi.Role.LABEL:
                text = node.get_text_iface()
                value = node.get_name() or (text and text.get_text(0, -1))
                if value:
                    return value

    control = eventually(button, "Named push button missing")
    before = eventually(counter, "Example counter missing")
    assert before == "Actions 0", before
    actions = control.get_action_iface()
    names = [actions.get_action_name(i) for i in range(actions.get_n_actions())]
    assert actions.do_action(names.index("click")), names
    eventually(lambda: counter() == "Actions 1", "Click did not reach the GPUI callback")
    return {"role": control.get_role_name(), "name": control.get_name(), "action": "click",
            "before": before, "after": counter()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int, help="PID of a freshly launched button example")
    print(json.dumps(verify(parser.parse_args().pid), indent=2))
