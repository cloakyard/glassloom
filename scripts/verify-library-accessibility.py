#!/usr/bin/env python3
"""Grade real Windows UI Automation actions, focus and selection against the native library."""
import argparse
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/interaction"
WINDOWS = runpy.run_path(str(ROOT / "scripts/verify-windows-library.py"))
ENGINE = EVIDENCE / "library-accessibility/windows/light"
STATES = {
    "opened": ("Lake", 4), "filtered": ("No selection", 1), "undo-edit": ("Lake", 4),
    "redo-edit": ("No selection", 1), "list-focus": ("No selection", 1),
    "selected": ("Pine", 1), "unfiltered": ("Larch", 4), "advanced": ("Pine", 4),
    "menu": ("Pine", 4), "confirmation": ("Pine", 4), "cancelled": ("Pine", 4),
    "after-up": ("Larch", 4), "reviewed": ("Larch", 4),
    "removed": ("No selection", 3), "navigated": ("Lake", 3),
}


def load(path):
    return json.loads(path.read_text())


def native_roles(study):
    return {r["state"]: r["focusedRole"] for r in load(EVIDENCE / study / "light/swiftui/observations.json")["states"]}


def focus(row):
    obj = row["automation"]["focused"]
    assert obj, (row["state"], "missing focused control")
    return [obj["role"], obj["name"]]


def field_and_rows(row, names, selected, query):
    controls = row["automation"]["controls"]
    fields = [c for c in controls if c["role"] == "Edit" and c["name"] == "Find places"]
    assert len(fields) == 1 and fields[0]["value"] == query, row["state"]
    assert any(c["role"] == "Tree" and c["name"] == "Places" for c in controls), row["state"]
    labels = {c["name"] for c in controls if c["role"] == "Text"}
    count = f"{len(names)} place" + ("s" if len(names) != 1 else "")
    assert {"Selected: " + selected, count} <= labels, (row["state"], labels)
    items = [c for c in controls if c["role"] == "TreeItem"]
    assert [c["name"] for c in items] == names, (row["state"], items)
    marked = [c["name"] for c in items if c["selected"]]
    assert marked == ([] if selected == "No selection" else [selected]), (row["state"], marked)


def isolated(row, role, title, buttons, child_role="Button"):
    controls = row["automation"]["controls"]
    actual = {(c["role"], c["name"]) for c in controls}
    expected = {(role, title), *((child_role, name) for name in buttons)}
    assert actual == expected and len(controls) == len(expected), (row["state"], actual, expected)
    assert tuple(focus(row)) in expected, (row["state"], focus(row))


def grade(folder, nav_dir, actions_dir):
    native_nav, native_actions = native_roles("library"), native_roles("library-actions")
    nav = load(nav_dir / "observations.json")["states"]
    rows = WINDOWS["observations"](folder, STATES)
    assert len({r["window"] for r in rows}) == 1
    captures = load(folder / "readback.json")
    assert set(captures) == set(STATES)
    all_names = ["Lake", "Lagoon", "Larch", "Pine"]
    native = {r["state"]: r for r in load(EVIDENCE / "library/light/swiftui/observations.json")["states"]}
    toolbar_error = [0.0] * 4
    for row in nav:
        name = row["state"]
        after = focus(row)
        assert after[0] == {"AXTextField": "Edit", "AXOutline": "Tree"}[native_nav[name]], (name, after)
        buttons = {c["name"]: c for c in row["automation"]["controls"] if c["role"] == "Button"}
        for label, button in native[name]["buttons"].items():
            assert buttons[label]["enabled"] == button["enabled"], (name, label)
            win, mac = buttons[label]["rect"], button["rect"]
            for index, (a, b) in enumerate(zip(win, mac)):
                toolbar_error[index] = max(toolbar_error[index], abs(a-b))
            assert win[2] > 0 and win[3] > 0 and 0 <= win[0] and win[0]+win[2] <= row["size"][0], (name, win)
        filtered = name in ("filtered", "tab", "pine", "restored", "wide-again")
        field_and_rows(row, ["Pine"] if filtered else all_names, WINDOWS["NAV"]["STATES"][name], "p" if filtered else "")
    nav_roles = {r["state"]: focus(r) for r in nav}
    assert native_nav["filtered"] == "AXTextField" and nav_roles["filtered"] == ["Edit", "Find places"]
    assert native_nav["tab"] == "AXOutline" and nav_roles["tab"] == ["Tree", "Places"]

    modal_states = {"other-alert": ("Text", "Review Lagoon?", ["Mark reviewed", "Cancel"]),
                    "alert": ("Text", "Review Larch?", ["Mark reviewed", "Cancel"]),
                    "keyboard-result": ("Text", "Review Larch?", ["Mark reviewed", "Cancel"])}
    for state in ("confirmation", "outside", "confirmation-return"):
        modal_states[state] = ("Pane", "Remove Larch?", ["Cancel", "Remove"])
    commands = list(WINDOWS["ACTIONS"]["COMMANDS"])
    receipt = {}
    for row in load(actions_dir / "observations.json")["states"]:
        name = row["state"]
        if name in modal_states:
            isolated(row, *modal_states[name])
        if name in ("menu-cancel", "alert-cancel", "confirmation-cancel", "removed", "navigate"):
            assert native_actions[name] == "AXOutline" and focus(row) == ["Tree", "Places"], name
        receipt[name] = focus(row)

    visible = {}
    for row in rows:
        name = row["state"]
        outcome = WINDOWS["action_outcome"](WINDOWS["read_lines"](folder, captures, name))
        assert (outcome["selection"], outcome["places"]) == STATES[name], (name, outcome)
        if name == "menu":
            menu = next(c for c in row["automation"]["controls"] if c["role"] == "Menu")
            isolated(row, "Menu", menu["name"], commands, "MenuItem")
            assert outcome["panel"] == "menu"
        elif name == "confirmation":
            isolated(row, *modal_states["confirmation"])
            assert outcome["command_target"] == "Larch" and outcome["panel"] == "confirmation"
        else:
            expected_counts = [int(name in ("reviewed", "removed", "navigated")), int(name in ("removed", "navigated"))]
            assert outcome["panel"] == "list" and outcome["receipts"] == expected_counts, (name, outcome)
            filtered = STATES[name][1] == 1
            names = ["Lake", "Lagoon", "Pine"] if name in ("removed","navigated") else all_names
            field_and_rows(row, ["Pine"] if filtered else names, STATES[name][0], "p" if filtered else "")
        if name in ("list-focus", "selected", "cancelled", "after-up", "reviewed", "removed", "navigated"):
            assert focus(row) == ["Tree", "Places"], (name, focus(row))
        if name in ("filtered", "undo-edit", "redo-edit"):
            assert focus(row) == ["Edit", "Find places"]
        visible[name] = dict(selection=outcome["selection"], places=outcome["places"], receipts=outcome["receipts"], focus=focus(row))
    return dict(max_toolbar_rect_difference_pt=toolbar_error, navigation_focus=nav_roles, row_action_focus=receipt, assistive_actions=visible,
                swiftui_find_and_tab=[native_nav[s] for s in ("filtered","tab")],
                windows_find_and_tab=[nav_roles[s] for s in ("filtered","tab")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ENGINE)
    parser.add_argument("--navigation", type=Path, default=EVIDENCE / "library/windows/light")
    parser.add_argument("--actions", type=Path, default=EVIDENCE / "library-actions/windows/light")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = grade(args.directory, args.navigation, args.actions)
    report = args.directory / "results.json"
    if args.check_recorded:
        assert load(report) == result, report
    else:
        report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"Graded {len(STATES)} assistive action states, {len(result['navigation_focus'])} navigation states and {len(result['row_action_focus'])-1} row-action states")
