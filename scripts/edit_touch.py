"""UTF-16 selections in the same rendered text controls on all three desktops."""

# Report changes at the exact input sample where they become visible.
# Cancellation restores the selection from before the long press.
STEPS = [
    (("initial",), ""),
    (("down", 340, 84), ""),
    (("up", 340, 84), "title 11 11"),
    (("down", 38, 84), ""),
    (("hold", 38, 84), "title 0 5"),  # Decomposed accent
    (("move", 340, 84), "title 0 11"),
    (("cancel", 340, 84), "title 11 11"),
    (("down", 340, 84), ""),
    (("hold", 340, 84), "title 6 11"),
    (("move", 22, 84), "title 0 11"),  # Extend left, then reverse
    (("move", 340, 84), "title 6 11"),
    (("up", 340, 84), ""),
    (("down", 42, 166), ""),
    (("hold", 42, 166), "route 12 19"),
    (("move", 32, 146), "route 0 19"),
    (("move", 340, 186), "route 12 42"),
    (("up", 340, 186), ""),
    (("down", 42, 146), ""),
    (("hold", 42, 146), "route 0 5"),
    (("down", 190, 166, 2), "route 12 42"),  # Second finger cancels once
    (("up", 190, 166, 2), ""),
    (("up", 42, 146), ""),
    (("down", 36, 276), ""),
    (("hold", 36, 276), "code 0 5"),
    (("move", 340, 276), ""),
    (("up", 340, 276), ""),
    (("down", 340, 146), ""),
    (("up", 340, 146), "route 11 11"),
    # Grab either handle without another hold. Cross the opposite end,
    # reverse direction and cancel with a second contact across lines.
    (("down", 38, 84), ""),
    (("hold", 38, 84), "title 0 5"),
    (("up", 38, 84), ""),
    (("down", 60, 92), ""),
    (("move", 340, 92), "title 0 11"),
    (("cancel", 340, 92), "title 0 5"),
    (("down", 29, 76), ""),
    (("move", 340, 76), "title 5 11"),
    (("move", 22, 76), "title 0 5"),
    (("up", 22, 76), ""),
    (("down", 60, 92), ""),
    (("move", 340, 92), "title 0 11"),
    (("up", 340, 92), ""),
    (("down", 42, 166), ""),
    (("hold", 42, 166), "route 12 19"),
    (("up", 42, 166), ""),
    (("down", 76, 178), ""),
    (("move", 340, 198), "route 12 42"),
    (("up", 340, 198), ""),
    (("down", 32, 156), ""),
    (("move", 22, 136), "route 0 42"),
    (("down", 160, 146, 2), "route 12 42"),
    (("up", 160, 146, 2), ""),
    (("up", 22, 136), ""),
    (("down", 340, 146), ""),
    (("up", 340, 146), "route 11 11"),
]


def samples():
    state = ""
    for event, change in STEPS:
        if change:
            state = change
            yield event, state, "selection " + state
        else:
            yield event, state


if __name__ == "__main__":
    import json
    print(json.dumps([[event, state] for event, state, *_ in samples()]))
