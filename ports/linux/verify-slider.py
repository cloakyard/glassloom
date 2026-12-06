#!/usr/bin/env python3
"""Read the real AT-SPI slider and optionally request a new numeric value."""
import json
import sys

from atspi_fixture import Atspi, descendants, eventually, example_application

app = example_application(int(sys.argv[1]))
slider = eventually(lambda: next((n for n in descendants(app)
                                  if n.get_role() == Atspi.Role.SLIDER and n.get_name() == "Glass strength"), None),
                    "Glass strength missing from the accessibility tree")
value = slider.get_value_iface()
limits = [value.get_minimum_value(), value.get_maximum_value(), value.get_minimum_increment()]
assert limits == [0, 100, 5], limits
expected = float(sys.argv[2])
if len(sys.argv) > 3:
    assert value.set_current_value(float(sys.argv[3])), "AT-SPI set failed"
eventually(lambda: value.get_current_value() == expected, "Missing slider value " + str(expected))
print(json.dumps(dict(label=slider.get_name(), role=slider.get_role_name(), limits=limits,
                      value=value.get_current_value(), focused=slider.get_state_set().contains(Atspi.StateType.FOCUSED))))
