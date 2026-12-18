"""Backend-independent gestures on the public ranges example, in logical points."""

SLIDER = "Glass strength"
STEPPER = "Fine adjustment"
GAUGE = "Current strength"


def interruptions(key, pointer, record, write):
    def click(x, y):
        pointer(x, y, "press")
        pointer(x, y, "release")

    key("Tab")
    record("tab", False)
    pointer(180, 77, "press")
    try:
        pointer(105, 77, "move")
        key("d")
        record("disabled-slider")
    finally:
        pointer(305, 77, "release")
    write(SLIDER, 90, blocked=True)
    click(280, 77)
    record("blocked-slider")

    key("d")
    key("Up")
    record("keyboard", False)
    pointer(350, 70, "press")
    try:
        key("s")
        record("disabled-stepper")
        # Re-enable while the button is still down, past the first repeat.
        key("s", settle=.65)
        record("stopped", False)
    finally:
        pointer(350, 70, "release")
    key("s")
    write(STEPPER, 90, blocked=True)
    click(350, 82)
    record("blocked-stepper")
    key("s")
    write(STEPPER, 48)
    write(GAUGE, 90, blocked=True)
    record("linked")

    pointer(180, 77, "press")
    try:
        pointer(255, 77, "move")
        key("Escape")
        pointer(105, 77, "move")
    finally:
        pointer(105, 77, "release")
    record("escape")
    write(SLIDER, 48)
    pointer(8, 8, "move")

    # Removing the final tab stop must leave the host shortcuts reachable.
    key("d")
    key("s")
    key("Tab")
    key("Up")
    record("all-disabled")
    key("s")
    key("Tab")
    key("Up")
    record("resumed-stepper", False)
    key("d")
    key("Tab")
    key("Down")
    record("resumed-slider")


def reverse_drag(pointer, record, write):
    record("middle")
    pointer(180, 77, "press")
    try:
        pointer(255, 77, "move")
        record("high")
        pointer(105, 77, "move")
    finally:
        pointer(105, 77, "release")
    record("low")
    pointer(350, 70, "press")
    pointer(350, 70, "release")
    record("increment", False)
    write(STEPPER, 48)
    pointer(8, 8, "move")
    record("restored")
