"""One set of input and state records for the public table example."""
import json
from pathlib import Path
import re

STEPS = Path(__file__).resolve().parents[1] / "reference/interaction/table.steps"


EDITS = Path(__file__).with_name("table_edits.steps")
GROUPS = Path(__file__).with_name("table_groups.steps")
COLUMNS = Path(__file__).with_name("table_columns.steps")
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


def column_frame(lines, name):
    keys = next(s for s in reversed(lines) if s.startswith("columns "))
    return dict(columns=json.loads(keys[8:]), **position_frame(lines, name))


def verify_columns(out, frames, *, check_focus=False):
    """Check the full keyed layout, selection and ordering after every event."""
    (out / "columns.json").write_text(json.dumps(frames, indent=2) + "\n")
    assert [row["state"] for row in frames] == [name for name, _ in steps(COLUMNS)]
    widths = dict(title=242, genre=172, tracks=109)
    order = list(widths)
    ids = list(range(1, 14))
    sort = "title"
    selection = 0
    # The fitted width belongs to the focused key, even after a move.
    tracks = "Tracks, column 1 of 3, 109 points wide"
    title = "Title, ascending, column 3 of 3, 242 points wide"
    labels = {
        "header": title, "middle": "Title, ascending, column 2 of 3, 242 points wide",
        "tracks": "Tracks, column 3 of 3, 109 points wide", "first": tracks, "limit": tracks,
        "numeric": "Tracks, ascending, column 1 of 3, 109 points wide",
        "width-title": title, "width-last": title, "width-first": tracks,
        "width-skip": "Cancel", "width-cancel": tracks, "width-confirm": "Apply",
        "width-commit": "Tracks, column 1 of 3, 130.5 points wide",
        "width-escape": "Genre, column 2 of 3, 172 points wide",
        "width-apply": "Genre, column 2 of 3, 238.5 points wide",
    }
    # Field values and button state come from AT-SPI, independently of layout logs.
    track_drafts = dict(open="109", hundred="1", nineteen="19", **{"too-big": "195"},
                        invalid="195", again="109", one="1", thirteen="13", whole="130",
                        dot="130.", ready="130.5")
    genre_drafts = dict(mouse="172", draft="2", genre="172", two="2", tens="23",
                        units="238", period="238.", maximum="238.5")
    for row in frames:
        name = row["state"]
        if name == "cascade":
            selection = 2
        elif name == "last":
            order = ["genre", "tracks", "title"]
        elif name == "middle":
            order = ["genre", "title", "tracks"]
        elif name == "first":
            order = ["tracks", "genre", "title"]
        elif name == "numeric":
            sort, ids = "tracks", [10, 5, 13, 12, 7, 3, 11, 8, 6, 2, 9, 4, 1]
        elif name == "title":
            sort, ids = "title", list(range(1, 14))
        elif name == "wider":
            widths.update(tracks=129, title=222)
        elif name == "reset":
            widths.update(tracks=109, title=242)
        elif name == "expanded":
            ids = [1, 14, 15, *range(2, 14)]
        elif name == "child":
            selection = 14
        elif name in ("parent", "ancestor"):
            selection = 1
        elif name == "close":
            ids = list(range(1, 14))
        elif name == "width-commit":
            widths.update(tracks=130.5, title=220.5)
        elif name == "width-apply":
            widths.update(genre=238.5, title=154)
        tolerance = .01 if name.startswith("width-") else 1
        assert row["columns"] == order, row
        assert all(abs(w - widths[k]) <= tolerance for k, w in zip(order, row["widths"], strict=True)), row
        assert row["ids"] == ids and row["column"] == sort and not row["descending"], row
        assert row["selection"] == selection and not row["requests"], row
        assert row["members"] == ([selection] if selection else []), row
        step = name.removeprefix("width-")
        if check_focus and name.startswith("width-") and (step in track_drafts or step in genre_drafts):
            field = "Tracks width, 84 to 194 points" if step in track_drafts else "Genre width, 114 to 238.5 points"
            assert row["focus"] == field, row
            assert row["draft"] == track_drafts.get(step, genre_drafts.get(step)), row
            assert row["enabled"] == (step in {"whole", "ready", "units", "maximum"}), row
        elif (check_focus or "focus" in row) and name in labels:
            assert row["focus"] == labels[name], row
        elif check_focus and selection:
            assert row["focus"] == {1: "Albums", 2: "Cascade", 14: "Blue Hour"}[selection], row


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
    if sys.argv[2:] in (["--positions"], ["--columns"]):
        frame, verify = ((column_frame, verify_columns) if sys.argv[2] == "--columns"
                         else (position_frame, verify_positions))
        lines, frames = [], []
        for line in (folder / "app.log").read_text().splitlines():
            if line.startswith("frame "):
                frames.append(frame(lines, line.split()[1]))
            else:
                lines.append(line)
        verify(folder, frames)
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
