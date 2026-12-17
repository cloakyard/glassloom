"""Common Waypoints actions. Drivers supply desktop input and observation."""


import os


def persistence(phase, size, key, drag, set_pages, sample):
    sample("initial")
    if phase == "save":
        # Reset while the committed width is *already* the default. A
        # comparison of the two widths alone would allow the late lift.
        with drag(181, 229):
            sample("pending")
            key("0")
            sample("same-defaults")
        sample("late-release")
        key("Right")
        sample("step")
        set_pages(305)
        sample("committed")
        with drag(495, 539):
            sample("preview")
            key("Escape")
        sample("cancelled")
    elif phase == "restore":
        size(612)
        sample("constrained")
        size(320)
        sample("compact")
        size(840)
        sample("wide")
        key("0")
        sample("defaults")
    elif phase == "future":
        set_pages(305)
        sample("session-only")
    else:
        raise ValueError(phase)


def replay(size, key, drag, tap, set_pages, sample):
    if phase := os.getenv("GLASS_WAYPOINTS_PHASE"):
        return persistence(phase, size, key, drag, set_pages, sample)
    sample("initial")
    with drag(181, 205):
        pass
    sample("widen")
    with drag(445, 497):
        sample("dragging")
        key("Escape")
    sample("cancelled")
    key("Right")
    sample("step")
    size(320)
    sample("compact")
    for shortcut, stage in (("2", "pages"), ("3", "note"), ("1", "back")):
        key(shortcut)
        sample(stage)
    for stage in ("journal", "entry"):
        tap(160, 271)
        sample(stage)
    size(480)
    sample("pair")
    size(840)
    sample("restored")
    key("r")
    sample("mirrored")
    tap(634, 140)
    key("Left")
    sample("rtl-step")
    # Make both widths non-default, then reset from the host during a
    # live preview. A subsequent physical release must not commit it.
    set_pages(305)
    sample("accessible")
    with drag(626, 578):
        sample("before-reset")
        key("0")
        sample("reset")
    sample("late-release")
    key("Left")
    sample("after-reset")
