"""One set of input and state records for the public table example."""
import json
from pathlib import Path
import re

STEPS = Path(__file__).resolve().parents[1] / "reference/interaction/table.steps"


EDITS = Path(__file__).with_name("table_edits.steps")
GROUPS = Path(__file__).with_name("table_groups.steps")


def steps(source=STEPS):
    for line in source.read_text().splitlines():
        name, *args = line.split(":")
        yield name, args


def read_state(line):
    match = re.fullmatch(r"table (\d+) (\w+) (true|false) (\[.*?\]) (\[.*?\])", line)
    if not match:
        raise ValueError(f"Invalid table callback: {line}")
    row, key, descending, widths, ids = match.groups()
    return dict(selection=int(row), column=key, descending=descending == "true",
                widths=json.loads(widths), ids=json.loads(ids))


def record(out, history, name, *, edit=False, **details):
    lines = (out / "app.log").read_text().splitlines()
    line = next(line for line in reversed(lines) if line.startswith("table "))
    file = "edits.json" if edit else "states.json"
    if name.startswith("group-"):
        file = "groups.json"
        details["members"] = json.loads(next(s[8:] for s in reversed(lines) if s.startswith("members ")))
        details["moves"] = sum(s.startswith("move_rows ") for s in lines)
    elif edit:
        details["moves"] = sum(s.startswith("move ") for s in lines)
    history.append(dict(state=name, **read_state(line), **details))
    (out / file).write_text(json.dumps(history, indent=2) + "\n")


if __name__ == "__main__":
    # The macOS driver runs in-process and inserts boundaries in its own log.
    import sys
    folder = Path(sys.argv[1])
    current = None
    sequence = [name for name, _ in steps()]
    moves = group_moves = 0
    frames, groups = [], []
    members = None
    for line in (folder / "app.log").read_text().splitlines():
        if line.startswith("table "):
            current = read_state(line)
        elif line.startswith("members "):
            members = json.loads(line[8:])
        elif line.startswith("move_rows "):
            group_moves += 1
        elif line.startswith("move "):
            moves += 1
        elif line.startswith("frame "):
            frame = dict(state=line.split()[1], **current)
            if frame["state"].startswith("group-"):
                groups.append(dict(frame, members=members, moves=group_moves))
                continue
            if len(frames) >= len(sequence):
                frame["moves"] = moves
            frames.append(frame)
    assert [r["state"] for r in frames] == sequence + [name for name, _ in steps(EDITS)]
    if not (folder / "outline.jsonl").exists():
        assert [r["state"] for r in groups] == [name for name, _ in steps(GROUPS)]
        (folder / "groups.json").write_text(json.dumps(groups, indent=2) + "\n")
    edits = frames[len(sequence):]
    frames = frames[:len(sequence)]
    (folder / "edits.json").write_text(json.dumps(edits, indent=2) + "\n")
    (folder / "states.json").write_text(json.dumps(frames, indent=2) + "\n")
