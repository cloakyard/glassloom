"""One set of input and state records for the public table example."""
import json
from pathlib import Path
import re

STEPS = Path(__file__).resolve().parents[1] / "reference/interaction/table.steps"


EDITS = Path(__file__).with_name("table_edits.steps")
GROUPS = Path(__file__).with_name("table_groups.steps")
POSITIONS = Path(__file__).with_name("table_positions.steps")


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


def position_frame(lines, name):
    last = next(line for line in reversed(lines) if line.startswith("table "))
    members = next(line for line in reversed(lines) if line.startswith("members "))
    requests = [s for s in lines if s.startswith(("move ", "move_rows "))]
    return dict(state=name, members=json.loads(members[8:]), requests=requests, **read_state(last))


def verify_positions(out, frames):
    """Verify every draft and dismissal as well as each committed order."""
    (out / "positions.json").write_text(json.dumps(frames, indent=2) + "\n")
    assert [row["state"] for row in frames] == [name for name, _ in steps(POSITIONS)]
    ids = list(range(1, 14))
    requests = []
    selection, members, column = 0, [], "title"
    for row in frames:
        name = row["state"]
        if name == "cascade":
            selection, members = 2, [2]
        elif name == "pair":
            selection, members = 3, [2, 3]
        elif name == "manual":
            column = "manual"
        elif name == "end":
            requests.append("move_rows [2, 3] None None")
            ids = [1, *range(4, 14), 2, 3]
        elif name == "back":
            requests.append("move_rows [2, 3] None Some(4)")
            ids = list(range(1, 14))
        elif name == "home":
            selection, members = 1, [1]
        elif name == "expand":
            ids = [1, 14, 15, *range(2, 14)]
        elif name == "child":
            selection, members = 14, [14]
        elif name == "commit":
            requests.append("move 14 Some(1) None")
            ids = [1, 15, 14, *range(2, 14)]
        assert row["requests"] == requests and row["ids"] == ids, row
        assert row["selection"] == selection and row["members"] == members and row["column"] == column, row
    print(f"{len(frames)} exact-position states, {len(requests)} accepted moves")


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
    if sys.argv[2:] == ["--positions"]:
        lines, frames = [], []
        for line in (folder / "app.log").read_text().splitlines():
            if line.startswith("frame "):
                frames.append(position_frame(lines, line.split()[1]))
            else:
                lines.append(line)
        verify_positions(folder, frames)
        raise SystemExit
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
