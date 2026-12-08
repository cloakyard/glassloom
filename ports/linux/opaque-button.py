"""Drive the same Large text button at five material strengths."""
import json
import sys
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, snapshot

pid, backend, scale, geometry, out = sys.argv[1:]
app = example_application(int(pid))
counts = {}


def controls():
    return [n for n in descendants(app) if n.get_role() == Atspi.Role.PUSH_BUTTON]


def counter():
    for node in descendants(app):
        if node.get_role() == Atspi.Role.LABEL:
            text = node.get_text_iface()
            value = node.get_name() or (text and text.get_text(0, -1))
            if value and value.startswith("Actions "):
                return int(value.split()[1])


def check(phase, expected, capture=True):
    time.sleep(.18)
    eventually(lambda: counter() == expected, f"{phase} expected {expected}, saw {counter()}")
    if capture:
        snapshot(backend, geometry, f"{out}/{phase}.png")
    counts[phase] = counter()
    assert counts[phase] == expected, counts


eventually(lambda: len(controls()) == 5, "Missing buttons")
names = [n.get_name() for n in controls()]
assert names == ["Soundings"]*5, names
with fixture_pointer(backend, int(scale), geometry) as pointer:
    pointer("move", 50, 40)
    check("rest", 0)
    for i, percent in enumerate((0, 10, 15, 50, 100)):
        pointer("move", 214, 40+62*i)
        pointer("press")
        check(f"held-{percent}", (1 << i)-1)
        if i == 0:
            pointer("move", 70, 40)
            check("outside", 0)
            pointer("move", 214, 40)
            check("reentered", 0)
        pointer("release")
        check(f"released-{percent}", (2 << i)-1)
        if i == 0:
            pointer("press")
            pointer("move", 70, 40)
            pointer("release")
            check("cancelled", 1)

actions = controls()[0].get_action_iface()
verbs = [actions.get_action_name(i) for i in range(actions.get_n_actions())]
assert actions.do_action(verbs.index("click"))
check("click", 32, capture=False)
print(json.dumps(dict(backend=backend, scale=int(scale), names=names, counts=counts), indent=2))
