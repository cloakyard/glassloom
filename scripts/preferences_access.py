"""Shared expectations for Preferences clients on AT-SPI, AppKit and UI Automation."""
from studio_capture import load

SWITCH = "Show notification previews on the lock screen"
STEPPER = "Repeat alerts"
GROUP = "Notification sound"
CHOICES = ("Bell", "Drop", "Ping")
SLIDER = "Alert volume"
SOUND = (GROUP, *CHOICES)
ORDER = (SWITCH, STEPPER, *SOUND, SLIDER)
RANGES = {STEPPER: (0, 5, 1, 5), SLIDER: (0, 1, 0.1, 1)}
ROLES = {
    "mac": ("AXCheckBox", "AXIncrementor", "AXRadioGroup", "AXRadioButton", "AXSlider"),
    "windows": ("Button", "Spinner", "Group", "RadioButton", "Slider"),
    "linux": ("toggle button", "spin button", "panel", "radio button", "slider"),
}


def check_values(host, step, controls, *, selected, previews, repeats, volume, disabled=(), visible=ORDER):
    switch, stepper, group, choice, slider = ROLES[host]
    roles = {SWITCH: switch, STEPPER: stepper, GROUP: group, SLIDER: slider, **dict.fromkeys(CHOICES, choice)}
    expected = {SWITCH: previews, STEPPER: repeats, SLIDER: volume,
                **{name: name == selected for name in CHOICES}}
    # Preserve the order returned by the external observer before indexing
    # by name. AT-SPI retains offscreen controls and the probe skips panels.
    if host == "linux":
        visible = tuple(name for name in ORDER if name != GROUP)
        if step == "open":
            frame, *controls = controls
            assert frame["role"] == "frame" and frame["name"] == "Preferences" and frame["enabled"], step
    names = tuple(c["name"] for c in controls)
    assert names == visible, (host, step, names, visible)
    peers = {c["name"]: c for c in controls}
    if host == "windows" and GROUP in peers:
        assert peers[GROUP]["selection"] == [selected], step
    for name, peer in peers.items():
        assert peer["enabled"] is (name not in disabled) and peer["role"] == roles[name], (step, peer)
        if name == GROUP:
            continue
        if host == "windows":
            if name == SWITCH:
                value = {"On": True, "Off": False}[peer["toggle"]]
            elif name in CHOICES:
                value = peer["selected"]
            else:
                limits = peer["range"]
                assert limits["readOnly"] is (name in disabled), (step, peer)
                assert tuple(limits[k] for k in ("min", "max", "step", "page")) == RANGES[name], (step, peer)
                value = limits["value"]
        elif host == "linux" and (name == SWITCH or name in CHOICES):
            value = peer["checked"]
        else:
            value = peer["value"]
        assert value == expected[name], (step, peer, expected[name])
    return peers


def check_events(host, step, events, peers, target, moved, selection=None, value_change=None):
    # A layout pass, a changed value or a commit on the current radio
    # button must not look like a second focus move.
    if host == "mac":
        expected = [("AXFocusedUIElementChanged", target)] if moved else []
        if selection:
            expected.append(("AXSelectedChildrenChanged", GROUP))
        if selection or value_change is not None:
            expected.append(("AXValueChanged", target))
        actual = [(e["event"], e["name"]) for e in events]
    else:
        expected = [("object:state-changed:focused", target, 1)] if moved else []
        if selection:
            expected.extend([("object:state-changed:checked", selection[0], 0),
                             ("object:state-changed:checked", selection[1], 1)])
        elif value_change is not None and target == SWITCH:
            expected.append(("object:state-changed:pressed", SWITCH, int(value_change)))
        elif value_change is not None:
            expected.append(("object:property-change:accessible-value", target, 0))
        actual = [(e["event"], e["name"], e["detail"]) for e in events]
    assert sorted(actual) == sorted(expected), (step, actual, expected)
    for event in events:
        peer = peers[event["name"]]
        # The AX observer re-reads each target after the input settles.
        # A stale peer can have the right name but the previous value or focus.
        if host == "mac":
            assert event == dict(peer, event=event["event"]), (step, event, peer)
        else:
            assert event["role"] == peer["role"], (step, event, peer)


def observations(folder, host, steps):
    rows = load(folder/"observations.json")
    if host == "windows":
        rows = rows["states"]
    if host == "mac":
        assert (folder/"keyboard-navigation.txt").read_text().strip() == "on"
    else:
        assert len({r["window"] for r in rows}) == 1
        assert all(r["title"] == "Preferences" and r["windows"] == 1 and not r.get("assisted") for r in rows)
    assert [row["state"] for row in rows] == steps
    return rows


def check_uia_bounds(row, peers, pane):
    step = row["state"]
    assert row["dpi"] == 96 and row["size"] == [640, 536], step
    top, bottom = pane or (0, row["size"][1])
    for peer in peers.values():
        x, y, w, h = peer["rect"]
        assert 0 <= x < x+w <= row["size"][0] and top <= y < y+h <= bottom, (step, peer)
    if GROUP in peers:
        # Each radio button must own a distinct portion of the visible group.
        left, y, w, h = peers[GROUP]["rect"]
        cursor = left
        for x, row_y, width, height in sorted(peers[name]["rect"] for name in CHOICES):
            assert (x, row_y, height) == (cursor, y, h), (step, x, row_y, height)
            cursor += width
        assert cursor == left+w, (step, cursor, left+w)


def check_focus(host, row, peers, expected, *, pane=None):
    step = row["state"]
    snapshot = row.get("automation", row)
    controls = snapshot["controls"]
    if host == "windows":
        check_uia_bounds(row, peers, pane)
    else:
        flags = [c["name"] for c in controls if c["focused"]]
        assert flags == ([] if host == "mac" and step == "open" else [expected]), (step, flags)
    if host == "linux" and step == "open":
        # The listener can attach just before or after the initial focus gain.
        frame = dict(name=expected, role="frame", event="object:state-changed:focused", detail=1)
        assert row["events"] in ([], [frame]), (step, row["events"])
    if host != "linux":
        focused = snapshot["focused"]
        assert focused["name"] == expected, (step, focused, expected)
        if step == "open":
            if host == "mac":
                assert focused["role"] == "AXWindow" and focused["focused"], focused
            else:
                assert focused["role"] == "Window" and focused == snapshot["root"], focused
        else:
            assert focused == peers[expected], (step, focused, peers[expected])
