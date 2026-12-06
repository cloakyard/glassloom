#!/usr/bin/env python3
"""Invoke the example's button over AT-SPI and read back its action counter."""
import argparse
import json
from atspi_fixture import Atspi, descendants, eventually, example_application


def verify(pid, sizes=None):
    window_app = example_application(pid)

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

    if sizes is not None:
        expected = f"Actions {(1 << (sizes + 1)) - 1}"
        eventually(lambda: counter() == expected, "Space reached the wrong button")
        names = [n.get_name() for n in descendants(window_app) if n.get_role() == Atspi.Role.PUSH_BUTTON]
        assert names == ["Route", "Soundings"] * 5, names
        return {"names": names, "status": expected}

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
    parser.add_argument("--sizes", type=int, choices=range(10))
    args = parser.parse_args()
    print(json.dumps(verify(args.pid, args.sizes), indent=2))
