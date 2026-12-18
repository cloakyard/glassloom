"""Shared expectations for Preferences clients on AT-SPI, AppKit and UI Automation."""
from studio_capture import load

SWITCH = "Show notification previews on the lock screen"
STEPPER = "Repeat alerts"
GROUP = "Notification sound"
CHOICES = ("Bell", "Drop", "Ping")
SLIDER = "Alert volume"
ROLES = {
    "mac": ("AXCheckBox", "AXIncrementor", "AXRadioGroup", "AXRadioButton", "AXSlider"),
    "windows": ("Button", "Spinner", "Group", "RadioButton", "Slider"),
    "linux": ("toggle button", "spin button", "panel", "radio button", "slider"),
}


def check_values(host, step, controls, *, selected, previews, repeats, volume, disabled=(), clipped=False):
    switch, stepper, group, choice, slider = ROLES[host]
    roles = {SWITCH: switch, STEPPER: stepper, GROUP: group, SLIDER: slider, **dict.fromkeys(CHOICES, choice)}
    expected = {SWITCH: previews, STEPPER: repeats, SLIDER: volume,
                **{name: name == selected for name in CHOICES}}
    peers = {c["name"]: c for c in controls if c["role"] != "frame"}
    assert len(peers) == sum(c["role"] != "frame" for c in controls), step
    # AppKit and UIA omit fully clipped peers in the scrolling pane.
    if host == "linux":
        assert set(peers) == set(expected), step
    elif not clipped:
        assert set(peers) == set(roles), step
    if GROUP in peers:
        assert set(CHOICES) <= peers.keys(), step
        if host == "windows":
            assert peers[GROUP]["selection"] == [selected], step
    for name, peer in peers.items():
        assert peer["enabled"] == (name not in disabled) and peer["role"] == roles[name], (step, peer)
        if name == GROUP:
            continue
        if host == "windows":
            if name == SWITCH:
                value = {"On": True, "Off": False}[peer["toggle"]]
            elif name in CHOICES:
                value = peer["selected"]
            else:
                assert peer["range"]["readOnly"] == (name in disabled)
                value = peer["range"]["value"]
        elif host == "linux" and (name == SWITCH or name in CHOICES):
            value = peer["checked"]
        else:
            value = peer["value"]
        assert value == expected[name], (step, peer, expected[name])
    return peers


def check_events(host, step, events, target, moved, selection=None, value_change=None):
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


def check_focus(host, row, peers, expected):
    step = row["state"]
    snapshot = row.get("automation", row)
    controls = snapshot["controls"]
    if host != "windows":
        flags = [c["name"] for c in controls if c["focused"]]
        assert flags == ([] if host == "mac" and step == "open" else [expected]), (step, flags)
    if host != "linux":
        focused = snapshot["focused"]
        assert focused["name"] == expected, (step, focused, expected)
        if step != "open":
            assert focused == peers[expected], (step, focused, peers[expected])
