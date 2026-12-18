#!/usr/bin/env python3
"""Compare Waypoints' live separator values and focus with the rendered pane edges."""
import argparse
import json
from pathlib import Path
from statistics import median

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
X11_SCALES = ("1", "1.25", "1.5", "2")
OUTPUT = ROOT / "evidence/interaction/navigation/linux/columns.json"
JOURNALS, PAGES = "Resize journals", "Resize pages"
# The splitter exposes the pane width before its one-point rule. Navigation
# callbacks include the rule, so the outer API has no half-open width offsets.
STAGES = {
    "initial": (181, 239), "widen": (205, 239), "dragging": (205, 291),
    "cancelled": (205, 239), "step": (205, 247),
    "compact": (), "pages": (), "note": (), "back": (), "journal": (), "entry": (),
    "pair": (239,), "restored": (205, 247), "mirrored": (205, 247), "rtl-step": (213, 247),
    "accessible": (213, 305), "before-reset": (261, 305), "reset": (181, 239),
    "late-release": (181, 239), "after-reset": (189, 239),
}
SINGLE = {"compact": "sidebar", "back": "sidebar", "pages": "content", "journal": "content",
          "note": "detail", "entry": "detail"}
COLORS = {"sidebar": (209, 231, 230), "content": (227, 236, 245), "detail": (255, 248, 237)}


def measure(path, scale, stage, widths, *, mirrored=False):
    names = list(COLORS)
    if stage in SINGLE:
        names = [SINGLE[stage]]
    elif stage == "pair":
        names = names[1:]
    width = 612 if stage == "constrained" else {1: 320, 2: 480, 3: 840}[len(names)]
    with Image.open(path) as frame:
        assert frame.size == (round(width*scale), round(440*scale)), (path, frame.size)
        y = round(90*scale)
        pixels = frame.convert("RGB").crop((0, y, frame.width, y+1))
        row = [pixels.getpixel((x, 0)) for x in range(frame.width)]
    if mirrored:
        row.reverse()
    assert row[0] == COLORS[names[0]] and row[-1] == COLORS[names[-1]], path
    # A focus highlight straddles the rule. Locate its center between the
    # two flat fills instead of grading its left edge as a divider.
    errors = []
    offset = 0
    for name, following, size in zip(names, names[1:], widths):
        end = len(row) - row[::-1].index(COLORS[name])
        start = row.index(COLORS[following])
        assert 0 <= start-end <= 8*scale+1, (path, end, start)
        center = (end+start)/2
        error = abs(center - (offset+size+.5)*scale)
        assert error <= 1, (path, name, center, error)
        errors.append(round(error, 3))
        offset += size+1
    assert sum(color in COLORS.values() for color in row) >= len(row)-len(widths)*(8*scale+1), path
    return errors


def verify(folder, windows=False):
    scale = float(folder.name)
    states = json.loads((folder/"states.json").read_text())
    assert list(states) == list(STAGES)
    report = {}
    for stage, expected in STAGES.items():
        row = states[stage]
        labels = (JOURNALS, PAGES)[2-len(expected):]
        assert set(row["values"]) == set(labels), (stage, row)
        values = []
        for label, size in zip(labels, expected):
            value, minimum, maximum = row["values"][label]
            assert minimum <= value <= maximum and abs(size-value) < .01, (stage, row)
            values.append(round(value, 2))
        # UI Automation focuses the adjusted range. AT-SPI leaves focus
        # on the previously stepped divider when adjusting its neighbour.
        if windows and stage == "accessible":
            focus = PAGES
        elif stage in ("widen", "rtl-step", "accessible", "before-reset", "reset", "late-release", "after-reset"):
            focus = JOURNALS
        elif stage in ("dragging", "cancelled", "step"):
            focus = PAGES
        else:
            focus = {
                "initial": "Waypoints", "compact": "Coast", "pages": "Low tide",
                "note": "Pages for Low tide", "back": "Coast", "journal": "Blue hour",
                "entry": "Pages for Juniper pass", "pair": "Pages for Juniper pass",
                "restored": "Pages for Juniper pass", "mirrored": "Pages for Juniper pass",
            }[stage]
        assert row["focused"] == [focus], (stage, row)
        mirrored = stage in ("mirrored", "rtl-step", "accessible", "before-reset", "reset",
                             "late-release", "after-reset")
        errors = measure(folder/(stage+".png"), scale, stage, values, mirrored=mirrored)
        report[stage] = dict(panes=values, focus=focus, edgeErrorPixels=errors)
    events = (folder/"app.log").read_text().splitlines()
    moves = [line.split()[1:] for line in events if line.startswith("resized ")]
    assert [(name, round(float(width), 2)) for name, width in moves] == [
        ("Sidebar", 206), ("Content", 248), ("Sidebar", 214),
        ("Content", 306), ("Sidebar", 190)], events
    assert [line for line in events if line.startswith("show ")] == [
        "show Content Coast Low tide", "show Detail Coast Low tide", "show Sidebar Coast Low tide",
        "show Content Highlands Blue hour", "show Detail Highlands Juniper pass"], events
    for stage in ("restored", "after-reset"):
        assert "Juniper pass" in states[stage]["buttons"]
    if windows:
        observations = json.loads((folder/"observations.json").read_text())["states"]
        assert [row["state"] for row in observations] == ["opened", *STAGES]
        assert all(row["dpi"] == 96 and row["window"] == observations[0]["window"]
                   for row in observations)
        return report, {}
    early = {step: row["earlyFrame"] for step, row in states.items() if row["earlyFrame"]}
    assert {file.name for file in folder.glob("*-first.png")} == {step+"-first.png" for step in early}
    return report, early


def speech(directory):
    # Orca may also echo the key or announce the frame. Check the actual
    # target within its own action interval. Later speech cannot fill a gap.
    spoken = ("widen", "dragging", "compact", "pages", "note", "back", "journal", "entry", "rtl-step")
    # Match the actual controlled pane, even when AT-SPI changes the other
    # separator without moving focus. No preview, reset or late lift may speak.
    commits = {"widen": JOURNALS, "step": PAGES, "rtl-step": JOURNALS,
               "accessible": PAGES, "after-reset": JOURNALS}
    results = {}
    for backend in ("x11", "wayland"):
        for scale in ("1", "2"):
            folder = directory/backend/scale
            trace, _ = verify(folder)
            report = json.loads((folder/"utterances.json").read_text())
            assert report["shutdown_complete"] and report["reader"].startswith("Orca version ")
            assert report["display"] == ("x11" if backend == "x11" else "isolated-xvfb")
            assert list(report["states"]) == list(STAGES)
            for stage in spoken:
                label = trace[stage]["focus"]
                phrases = [s.rstrip(".") for s in report["states"][stage]]
                expected = ("vertical splitter " + label if label in (JOURNALS, PAGES)
                            else label + " button")
                assert expected in phrases, (folder, stage, expected, phrases)
                assert "Journals button" not in phrases, (folder, stage, phrases)
            for stage, phrases in report["states"].items():
                expected = []
                if stage in commits:
                    label = commits[stage]
                    value = trace[stage]["panes"][(JOURNALS, PAGES).index(label)]
                    expected.append(f"{label}, {value:g} points")
                sizes = [s.rstrip(".") for s in phrases if " point" in s]
                assert sizes == expected, (folder, stage, expected, phrases)
            results[f"{backend}-{scale}"] = report
    return dict(measurement="Generated Orca utterances on private desktops, without audio capture",
                checkedStages=spoken, checkedCount=len(spoken)*len(results),
                resizeStages=commits, resizeCount=len(commits)*len(results),
                silentSizeCount=(len(STAGES)-len(commits))*len(results), recordings=results)


def repaint(directory):
    colors = [bytes(color).hex() for color in COLORS.values()]
    scales = {}
    for scale in X11_SCALES:
        data = json.loads((directory/scale/"repaint.json").read_text())
        assert data["scale"] == float(scale)
        sequence = data["transitions"]
        assert [s["width"] for s in sequence] == [480, 840]*10
        summary = {}
        for offset, label in enumerate(("shrink", "expand")):
            frames = [s["samples"] for s in sequence[offset::2]]
            for samples in frames:
                assert samples[-1]["rgb"] == (colors if offset else colors[1:])
                times = [s["ms"] for s in samples]
                assert 0 <= times[0] and times == sorted(times)
            elapsed = [s[-1]["ms"] for s in frames]
            summary[label] = dict(
                completed=len(elapsed),
                blackRightEdgeAtFirstRead=sum(s[0]["rgb"][-1] == "000000" for s in frames),
                medianMs=round(median(elapsed), 2), maxMs=max(elapsed))
        scales[scale] = summary
    return dict(platform="Linux Xvfb, software Vulkan",
                measurement="Request to first matching pane colors at y=90, sampled without further input",
                scales=scales)


def persistence(directory):
    # Read each launch independently. Values come from AT-SPI or UI Automation.
    # Measure the actual pane boundaries too, including at both minimums.
    backend = (directory/"backend.txt").read_text().strip()
    assert backend in ("windows", "x11", "wayland")
    normal = (181, 239)
    saved = (189, 305)
    phases = {
        "save": {"initial": normal, "pending": (229, 239), "same-defaults": normal,
                 "late-release": normal, "step": (189, 239), "committed": saved,
                 "preview": (189, 349), "cancelled": saved},
        "restore": {"initial": saved, "constrained": (159, 211), "compact": (),
                    "wide": saved, "defaults": normal},
        "future": {"initial": normal, "session-only": (181, 305)},
    }
    result = {}
    for phase, expected in phases.items():
        root = directory/phase
        layout = {
            "save": dict(version=1, sidebarWidth=190, contentWidth=306),
            "restore": dict(version=1, sidebarWidth=182, contentWidth=240),
            "future": dict(version=2, sidebarWidth=215, contentWidth=272),
        }[phase]
        runs = {}
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            actual = json.loads((folder/"waypoints-layout.json").read_text())
            assert actual == layout, (folder, actual)
            states = json.loads((folder/"states.json").read_text())
            assert list(states) == list(expected), (folder, states.keys())
            errors = []
            for stage, widths in expected.items():
                row = states[stage]
                values = row["values"]
                assert set(values) == ({JOURNALS, PAGES} if widths else set()), row
                for name, width in zip((JOURNALS, PAGES), widths):
                    current, low, high = values[name]
                    assert low <= current <= high and abs(current-width) < .01, (folder, stage, row)
                if stage in ("pending", "same-defaults", "late-release", "step"):
                    assert row["focused"] == [JOURNALS], (folder, stage, row)
                errors.extend(measure(folder/(stage+".png"), float(folder.name), stage, widths))
            log = (folder/"app.log").read_text().splitlines()
            callbacks = [line.split()[1:] for line in log if line.startswith("resized ")]
            assert callbacks == {"save": [["Sidebar", "190"], ["Content", "306"]], "restore": [],
                                 "future": [["Content", "306"]]}[phase], (phase, callbacks)
            runs[folder.name] = dict(maxDividerErrorPixels=max(errors), centers=len(errors))
        scales = {"windows": {"1"}, "x11": set(X11_SCALES), "wayland": {"1", "2"}}
        assert set(runs) == scales[backend], runs.keys()
        result[phase] = dict(layout=layout, panes=expected, runs=runs)
    return dict(backend=backend, phases=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true")
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--persistence", action="store_true", help="grade three independent Waypoints launches")
    backend.add_argument("--wayland", action="store_true", help="grade both Sway output scales")
    backend.add_argument("--windows", action="store_true", help="grade Win32 input and UI Automation at 96 DPI")
    backend.add_argument("--repaint", action="store_true", help="grade repeated X11 resizes")
    backend.add_argument("--speech", action="store_true", help="check Orca on X11 and Wayland at 1× and 2×")
    args = parser.parse_args()
    if args.persistence:
        result = persistence(args.directory)
        if args.write:
            name = result["backend"]
            parent = OUTPUT.parents[1] / ("windows" if name == "windows" else "linux")
            (parent/(name+"-persistence.json")).write_text(json.dumps(result, indent=2)+"\n")
        print(result["backend"], "verified save, restore, reset and future version protection")
        return
    if args.speech:
        result = speech(args.directory)
        if args.write:
            OUTPUT.with_name("column-speech.json").write_text(json.dumps(result, indent=2)+"\n")
        print(result["checkedCount"], "focus announcements,", result["resizeCount"],
              "committed sizes and", result["silentSizeCount"], "actions without size announcements")
        return
    if args.repaint:
        result = repaint(args.directory)
        if args.write:
            OUTPUT.with_name("repaint.json").write_text(json.dumps(result, indent=2)+"\n")
        print(result["scales"])
        return
    scales = ("1", "2") if args.wayland else X11_SCALES
    if args.windows:
        scales = ("1",)
    recordings, early = {}, {}
    for scale in scales:
        recordings[scale], early[scale] = verify(args.directory/scale, args.windows)
    first = recordings["1"]
    # Keep a single trace only when all accessibility states agree across scales.
    def trace(rows):
        return {stage: [row["panes"], row["focus"]] for stage, row in rows.items()}

    assert all(trace(rows) == trace(first) for rows in recordings.values())
    errors = {scale: [e for row in rows.values() for e in row["edgeErrorPixels"]]
              for scale, rows in recordings.items()}
    platform = "Linux Wayland" if args.wayland else "Linux X11"
    result = dict(platform=platform, units="Logical pane widths excluding rules, then focused accessible name",
                  states=trace(first), maxDividerErrorPixels={k: max(v) for k, v in errors.items()},
                  stateCount=sum(map(len, recordings.values())), dividerCount=sum(map(len, errors.values())),
                  earlyFrames=early)
    output = OUTPUT.with_name("wayland-columns.json") if args.wayland else OUTPUT
    if args.windows:
        output = OUTPUT.parents[1] / "windows/columns.json"
        result["platform"] = "Windows 96 DPI"
        del result["earlyFrames"]
    if args.write:
        output.write_text(json.dumps(result, indent=2)+"\n")
    print(result["stateCount"], "states,", result["dividerCount"], "divider centers,", result["maxDividerErrorPixels"])


if __name__ == "__main__":
    main()
