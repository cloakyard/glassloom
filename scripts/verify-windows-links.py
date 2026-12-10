#!/usr/bin/env python3
"""Compare Windows URL routing, label ink and assistive controls with the SwiftUI link fixture."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

LINKS = runpy.run_path(str(Path(__file__).with_name("verify-links.py")))
ROOT = LINKS["ROOT"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def grade(folder, theme):
    reference = ROOT / "navigation" / theme / "swiftui"
    native = LINKS["study"](reference, theme, require_navigation=True)
    phases = read(reference / "links.json")["phases"]
    # The final Windows-only action repeats Invoke with the client's default automatic focus.
    default_action = dict(name="default-ax", focus=0, actions=phases[-1]["actions"] + 100)
    events = read(folder / "links.json")
    windows = read(folder / "observations.json")["states"]
    assert events and all(row["runtime_id"] for row in events)
    assert len({tuple(row["runtime_id"]) for row in events}) == 1
    assert len({w["window"] for w in windows}) == 1
    assert [line.removeprefix("link opened ") for line in (folder / "app.log").read_text().splitlines()
            if line.startswith("link opened ")] == events[-1]["opens"]
    urls = {s: read(reference/(s+"-ax.json"))[0]["url"] for s in ("first", "changed")}
    roles = ["Hyperlink", "Text", "Text", "Text"]
    expected_controls = list(zip(roles, LINKS["TITLES"], strict=True))
    receipt, ink, boxes, hashes = {}, {}, {}, {}
    for win, event, phase in zip(windows, events, [*phases, default_action], strict=True):
        state = phase["name"]
        assert win["state"] == event["name"] == state
        assert win["size"] == [360, 340] and win["dpi"] == 96 and win["windows"] == 1 and win["translation_px"] == [0, 0]
        auto = win["automation"]
        controls = auto["controls"]
        assert [(c["role"], c["name"]) for c in controls] == expected_controls, (state, controls)
        link = controls[0]
        disabled = state.startswith("disabled")
        destination = urls["changed"] if state in ("changed", "changed-ax", "reopened", "default-ax") else urls["first"]
        assert event["auto_set_focus"] == (state == "default-ax")
        assert link["enabled"] == (not disabled) and event["invoke"] and event["read_only"], (state, event)
        assert link["value"] == event["destination"] == destination
        focus = auto["focused"] or {}
        focused = (focus.get("role"), focus.get("name")) == ("Hyperlink", "Field notes")
        assert focused == (phase["focus"] == 0), (state, focus)
        replacement, initial = divmod(phase["actions"], 100)
        assert event["opens"] == [urls["first"]]*initial + [urls["changed"]]*replacement, (state, event["opens"])
        if state == "disabled-ax":
            assert event["cached_invoke"] == "0x80040200", event  # UIA_E_ELEMENTNOTENABLED
        frame = LINKS["read"](folder, state, 1)
        tile = LINKS["row"](frame, 1, 0)
        assert (tile[0, 0].mean() < 128) == (theme == "dark")
        ink[state] = LINKS["ink"](frame, 1)
        bounds = LINKS["bounds"](abs(tile-tile[0, 0]).max(2) > 22, 1)
        assert (bounds[3]-bounds[2] >= 18) == focused, (state, bounds)
        boxes[state] = bounds
        if state == "rest":
            labels = LINKS["labels"](frame, 1)
            for i, c in enumerate(controls):
                x, y, width, height = c["rect"]
                assert abs(x + width/2 - 180) <= 1 and abs(y + height/2 - (50+i*70)) <= 1
                assert width > 0 and height > 0
        hashes[state] = hashlib.sha256((folder/(state+".png")).read_bytes()).hexdigest()
        receipt[state] = dict(opens=len(event["opens"]), destination=destination, focused=focused, enabled=not disabled)
    for state, sample in ink.items():
        baseline = "disabled" if state.startswith("disabled") else "held" if state in ("held", "back") else "rest"
        assert LINKS["peak"](sample, ink[baseline]) <= 4, (state, sample, ink[baseline])
    colors = {k: ink[k] for k in ("rest", "held", "disabled")}
    assert LINKS["peak"](colors["rest"], colors["held"]) > 20 and LINKS["peak"](colors["rest"], colors["disabled"]) > 60
    actual_opens = {kind: events[-2]["opens"].count(urls[key]) for kind, key in
                    (("initial", "first"), ("replacement", "changed"))}
    assert actual_opens == native["opens"]
    trial = dict(labelBoundsPt=labels, focusBoundsPt=boxes["focus"], sRGB=colors)
    return dict(appearance=theme, states=receipt, opens=actual_opens, disabled_invoke="UIA_E_ELEMENTNOTENABLED",
                matched_native_states=len(phases), names=LINKS["TITLES"], **trial,
                errors=LINKS["errors"](native, trial, max_bounds_error=5),
                windows_frames=hashes, swiftui_frames={s: hashlib.sha256((reference/(s+".png")).read_bytes()).hexdigest()
                                                       for s in LINKS["STEPS"]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    folder = args.folder or ROOT / "windows" / args.theme
    result = grade(folder, args.theme)
    path = folder / "results.json"
    if args.check_recorded:
        assert result == read(path), path
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print("Windows links", args.theme, result["opens"], result["errors"])
