#!/usr/bin/env python3
"""Open and operate the running GPUI confirmation sheet over AT-SPI."""
import json
import os
import sys
from atspi_fixture import Atspi, descendants, eventually, example_application

app = example_application(int(sys.argv[1]))


def find(name):
    return next((node for node in descendants(app) if node.get_name() == name), None)


def click(node):
    actions = node.get_action_iface()
    names = [actions.get_action_name(i) for i in range(actions.get_n_actions())]
    assert actions.do_action(names.index("click")), names


def status():
    for node in descendants(app):
        if node.get_role() == Atspi.Role.LABEL:
            text = node.get_text_iface()
            value = node.get_name() or (text and text.get_text(0, -1))
            if value:
                return value


step = sys.argv[2]
if os.environ.get("GLASS_SHEET_RECOVERY") == "1":
    # Read the live interfaces on every poll. A cached disabled node can
    # outlive the dialog and hide its restored click action from this client.
    app.set_cache_mask(Atspi.Cache.NONE)
    opened = step in ("open", "remove")
    removed = step in ("remove", "fallback", "activate", "next", "other", "wrap")
    names = ["Places", "Route"] if removed else ["Places", "Map options", "Layers", "Route"]

    def recovered():
        dialogs = [n.get_name() for n in descendants(app) if n.get_role() == Atspi.Role.DIALOG]
        buttons = [name for name in ("Places", "Map options", "Layers", "Route") if find(name)]
        if (dialogs != (["Reset view?"] if opened else []) or buttons != names
                or bool(find("Cancel")) != opened or bool(find("Review")) != opened):
            return None
        # AT-SPI can remove the dialog before it refreshes the host actions.
        for name in buttons:
            node = find(name)
            if not node:
                return None
            actions = node.get_action_iface()
            clickable = actions and any(actions.get_action_name(i) == "click" for i in range(actions.get_n_actions()))
            if bool(clickable) != (not opened):
                return None
        value = status()
        if value:
            return dict(open=opened, buttons=buttons, status=value)

    print(json.dumps(eventually(recovered, "Wrong surviving controls or actions at " + step)))
    sys.exit(0)

if os.environ.get("GLASS_SHEET_NESTED") == "1":
    target = {"parent": "Map options", "child": "Review", "apply": "Reset"}.get(step)
    if target:
        click(eventually(lambda: find(target), "Missing " + target))
    child = step in ("child", "tab", "wrap", "reopen")
    parent = step in ("parent", "review", "back", "apply", "again", "remove")
    title = "Reset map?" if child else "Reset view?" if parent else None
    removed = step in ("remove", "fallback", "activate", "next", "other")

    def settled():
        dialogs = [n.get_name() for n in descendants(app) if n.get_role() == Atspi.Role.DIALOG]
        return (dialogs == ([title] if title else []) and
                bool(find("Map options")) != removed and
                bool(find("Review")) == parent and bool(find("Reset")) == child and
                bool(find("Cancel")) == bool(title))

    eventually(settled, "Expected only the active dialog at " + step)
    if title:
        for label in ["Places", "Layers"] + ([] if removed else ["Map options"]):
            actions = find(label).get_action_iface()
            assert not actions or actions.get_n_actions() == 0, (step, label)
    print(json.dumps(dict(dialog=title, status=status(), removed=removed)))
    sys.exit(0)

if step == "open":
    click(eventually(lambda: find("Map options"), "Missing opener"))
elif step == "reset":
    click(eventually(lambda: find("Reset"), "Missing confirmation action"))

opened = step not in ("escape", "reset")
expected = {"escape": "Reset 0 / Cancel 1", "reopen": "Reset 0 / Cancel 1",
            "reset": "Reset 1 / Cancel 1"}.get(step, "Reset 0 / Cancel 0")
eventually(lambda: status() == expected and bool(find("Reset")) == opened, "Unexpected sheet state")
if opened:
    dialog = find("Reset view?")
    assert dialog and dialog.get_role() == Atspi.Role.DIALOG
    assert find("Cancel") and find("Reset")
    background = find("Map options").get_action_iface()
    assert not background or background.get_n_actions() == 0
print(json.dumps(dict(open=opened, status=status(), dialog=dialog.get_name() if opened else None)))
