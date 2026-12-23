"""Same contacts, expected callbacks and playback settings on each desktop."""
from calendar_touch import tap

INITIAL = ("Mixed", False, 0, 1)
OPTIONS = ("Low", "Auto", "High")


def slide(x, y, end_x, end_y, finish="up"):
    return [("down", x, y), ("move", end_x, end_y), (finish, end_x, end_y)]


def gestures():
    yield [("initial",)], INITIAL
    yield tap(36, 68), ("On", False, 0, 1), "playback normalize On false 0 1"
    yield tap(280, 85), ("On", False, 0, 1)  # Disabled
    yield slide(199, 68, 205, 68), ("On", False, 0, 1)  # Drift into the next box
    yield tap(110, 86), ("Off", False, 0, 1), "playback normalize Off false 0 1"
    yield tap(296, 112), ("Off", True, 0, 1), "playback autoplay Off true 0 1"
    yield slide(366, 112, 296, 112), ("Off", False, 0, 1), "playback autoplay Off false 0 1"
    yield slide(296, 112, 366, 112, "cancel"), ("Off", False, 0, 1)
    yield slide(296, 112, 296, 166), ("Off", False, 0, 1)
    yield tap(250, 156), ("Off", False, 0, 1)  # Disabled option
    yield slide(296, 156, 290, 156), ("Off", False, 0, 1)
    yield tap(292, 156), ("Off", False, 2, 1), "playback quality Off false 2 1"
    yield tap(320, 174), ("Off", False, 2, 1)  # Already selected
    yield tap(140, 191), ("Off", False, 0, 1), "playback quality Off false 0 1"
    # Waiting past the mouse repeat delay must still produce one step on lift.
    yield [("down", 332, 200), ("hold", 332, 200), ("up", 332, 200)], (
        "Off", False, 0, 2), "playback repeat Off false 0 2"
    yield slide(368, 236, 368, 242), ("Off", False, 0, 2)
    yield tap(368, 200), ("Off", False, 0, 3), "playback repeat Off false 0 3"
    yield tap(368, 200), ("Off", False, 0, 3)  # Upper limit
    yield tap(368, 240), ("Off", False, 0, 2), "playback repeat Off false 0 2"
    yield tap(350, 236), ("Off", False, 0, 3), "playback repeat Off false 0 3"
    yield tap(260, 330), INITIAL, "playback reset Mixed false 0 1"

    # Cross the disabled middle without publishing a transient selection.
    high = ("Mixed", False, 2, 1)
    yield slide(170, 172, 320, 172, "cancel"), INITIAL
    yield slide(250, 172, 320, 172), INITIAL  # Disabled origin
    yield slide(170, 172, 250, 172), INITIAL  # Disabled destination
    yield [("down", 170, 172), ("move", 320, 172), ("move", 320, 212), ("up", 320, 212)], INITIAL
    yield [("down", 170, 172), ("move", 320, 172), ("move", 170, 172), ("up", 170, 172)], INITIAL
    yield [("down", 170, 172), ("move", 320, 172), ("down", 260, 320, 2),
           ("up", 320, 172), ("up", 260, 320, 2)], INITIAL
    # Extra target height, re-entry and a clean drag after interruption.
    yield [("down", 170, 156), ("move", 250, 156), ("move", 320, 156),
           ("up", 320, 156)], high, "playback quality Mixed false 2 1"
    yield [("down", 320, 172), ("move", 170, 172), ("move", 170, 210),
           ("move", 170, 172), ("up", 170, 172)], INITIAL, "playback quality Mixed false 0 1"


def samples():
    previous = INITIAL
    for events, current, *callbacks in gestures():
        for event in events[:-1]:
            yield event, previous
        yield events[-1], current, *callbacks
        previous = current


def verify_mac(stage, nodes, expected):
    normalize, autoplay, quality, repeats = expected
    for name, value, enabled in (("Normalize audio", {"Off": 0, "On": 1, "Mixed": 2}[normalize], True),
                                 ("Lossless", 0, False), ("Autoplay", autoplay, True)):
        box = nodes[name]
        if (box["role"], box["value"], box["enabled"]) != ("AXCheckBox", value, enabled):
            raise ValueError((stage, name, box, expected))
    options = [[label, i != 1, i == quality] for i, label in enumerate(OPTIONS)]
    if (nodes["Quality"]["role"] != "AXRadioGroup" or nodes["Quality"]["choices"] != options
            or nodes["Repeats"]["role"] != "AXIncrementor" or nodes["Repeats"]["value"] != repeats):
        raise ValueError((stage, nodes, expected))


def verify_windows(stage, nodes, expected):
    normalize, autoplay, quality, repeats = expected
    for name, value, enabled in (("Normalize audio", "Indeterminate" if normalize == "Mixed" else normalize, True),
                                 ("Lossless", "Off", False), ("Autoplay", "On" if autoplay else "Off", True)):
        box = nodes[name]
        if (box["toggle"], box["enabled"]) != (value, enabled) or (
                name != "Autoplay" and box["role"] != "CheckBox"):
            raise ValueError((stage, name, box, expected))
    for i, name in enumerate(OPTIONS):
        option = nodes[name]
        if (option["role"], option["enabled"], option["selected"]) != ("RadioButton", i != 1, i == quality):
            raise ValueError((stage, name, option, expected))
    if nodes["Repeats"]["range"]["value"] != repeats:
        raise ValueError((stage, nodes["Repeats"], expected))


if __name__ == "__main__":
    import json
    changes = 0
    steps = []
    for event, state, *callbacks in samples():
        changes += len(callbacks)
        steps.append([event, *state, changes])
    print(json.dumps(steps))
