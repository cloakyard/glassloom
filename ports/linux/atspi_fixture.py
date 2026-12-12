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


def click_state(node):
    """Read both availability flags independently of the exported actions."""
    state = node.get_state_set()
    iface = node.get_action_iface()
    flags = dict(enabled=state.contains(Atspi.StateType.ENABLED),
                 sensitive=state.contains(Atspi.StateType.SENSITIVE),
                 actions=[iface.get_action_name(i) for i in range(iface.get_n_actions())] if iface else [])
    assert flags["enabled"] == flags["sensitive"] == ("click" in flags["actions"]), (node.get_name(), flags)
    return flags


def eventually(read, description):
    for _ in range(60):
        value = read()
        if value:
            return value
        time.sleep(0.2)
    raise RuntimeError(description)


def example_application(pid):
    desktop = Atspi.get_desktop(0)

    def app():
        for i in range(desktop.get_child_count()):
            candidate = desktop.get_child_at_index(i)
            if candidate and candidate.get_process_id() == pid:
                return candidate

    return eventually(app, "Example missing from desktop accessibility tree")
