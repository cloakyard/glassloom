#!/usr/bin/env python3
"""Compare Waypoints' live separator values and focus with the rendered pane edges."""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "evidence/interaction/navigation/linux/columns.json"
JOURNALS, PAGES = "Resize journals", "Resize pages"
# The splitter exposes the pane width before its one-point rule. Navigation
# callbacks include the rule, so the outer API has no half-open width offsets.
STAGES = {
    "initial": (181, 239), "widen": (205, 239), "dragging": (205, 291),
    "cancelled": (205, 239), "step": (205, 247),
    "compact": (), "pages": (), "note": (), "journal": (), "entry": (),
    "pair": (239,), "restored": (205, 247), "mirrored": (205, 247), "rtl-step": (213, 247),
}
SINGLE = {"compact": "sidebar", "pages": "content", "journal": "content",
          "note": "detail", "entry": "detail"}
COLORS = {"sidebar": (209, 231, 230), "content": (227, 236, 245), "detail": (255, 248, 237)}


def measure(path, scale, stage, widths):
    names = list(COLORS)
    if stage in SINGLE:
        names = [SINGLE[stage]]
    elif stage == "pair":
        names = names[1:]
    width = {1: 320, 2: 480, 3: 840}[len(names)]
    with Image.open(path) as frame:
        assert frame.size == (round(width*scale), round(440*scale)), (path, frame.size)
        y = round(90*scale)
        pixels = frame.convert("RGB").crop((0, y, frame.width, y+1))
        row = [pixels.getpixel((x, 0)) for x in range(frame.width)]
    if stage in ("mirrored", "rtl-step"):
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


def verify(folder):
    scale = float(folder.name)
    states = json.loads((folder/"states.json").read_text())
    assert states.keys() == STAGES.keys()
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
        focus = {"initial": "Waypoints", "widen": JOURNALS, "rtl-step": JOURNALS,
                 "dragging": PAGES, "cancelled": PAGES, "step": PAGES}.get(stage, "Journals")
        assert row["focused"] == [focus], (stage, row)
        errors = measure(folder/(stage+".png"), scale, stage, values)
        report[stage] = dict(panes=values, focus=focus, edgeErrorPixels=errors)
    events = (folder/"app.log").read_text().splitlines()
    moves = [line.split()[1:] for line in events if line.startswith("resized ")]
    assert [(name, round(float(width), 2)) for name, width in moves] == [
        ("Sidebar", 206), ("Content", 248), ("Sidebar", 214)], events
    assert [line for line in events if line.startswith("show ")] == [
        "show Content Coast Low tide", "show Detail Coast Low tide", "show Sidebar Coast Low tide",
        "show Content Highlands Blue hour", "show Detail Highlands Juniper pass"], events
    assert "Juniper pass" in states["restored"]["buttons"]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    recordings = {scale: verify(args.directory/scale) for scale in ("1", "1.25", "1.5", "2")}
    first = recordings["1"]
    # Keep a single trace only when all accessibility states agree across scales.
    def trace(rows):
        return {stage: [row["panes"], row["focus"]] for stage, row in rows.items()}

    assert all(trace(rows) == trace(first) for rows in recordings.values())
    errors = {scale: [e for row in rows.values() for e in row["edgeErrorPixels"]]
              for scale, rows in recordings.items()}
    result = dict(platform="Linux X11", units="Logical pane widths excluding rules, then focused accessible name",
                  states=trace(first), maxDividerErrorPixels={k: max(v) for k, v in errors.items()},
                  stateCount=sum(map(len, recordings.values())), dividerCount=sum(map(len, errors.values())),
                  incompleteFirstFrames={scale: sorted(p.name for p in (args.directory/scale).glob("*-before-paint.png"))
                                         for scale in recordings})
    if args.write:
        OUTPUT.write_text(json.dumps(result, indent=2)+"\n")
    print(result["stateCount"], "states,", result["dividerCount"], "divider centers,", result["maxDividerErrorPixels"])


if __name__ == "__main__":
    main()
