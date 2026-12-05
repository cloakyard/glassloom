#!/usr/bin/env python3
"""Select a segment in a running example using the public Linux accessibility tree."""
import argparse
import json

from atspi_fixture import Atspi, descendants, eventually, example_application


def verify(pid):
    app = example_application(pid)

    def choices():
        return {node.get_name(): node for node in descendants(app)
                if node.get_role() == Atspi.Role.RADIO_BUTTON and node.get_parent().get_name() == "Range"}

    radios = eventually(choices, "Named radio group missing")
    labels = ["Near", "Mid", "Far"]
    assert list(radios) == labels, list(radios)

    def selected():
        return [name for name, node in radios.items() if node.get_state_set().contains(Atspi.StateType.CHECKED)]

    assert selected() == ["Near"], selected()
    action = radios["Far"].get_action_iface()
    names = [action.get_action_name(i) for i in range(action.get_n_actions())]
    assert action.do_action(names.index("click")), names
    eventually(lambda: selected() == ["Far"], "Click did not move the selected value")
    return {"group": "Range", "choices": labels, "initial": "Near", "afterClick": selected()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    print(json.dumps(verify(parser.parse_args().pid), indent=2))
