"""Check the SwiftUI window replay alongside the archived Mac Writing Desk run."""
import csv
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
studio = here.parents[2] / "studio" / "mac"
source = Path(sys.argv[1]) if len(sys.argv) == 2 else here

with (studio / "windows.tsv").open() as stream:
    gpui = {step: (title, int(count), number)
            for step, title, count, number in csv.reader(stream, delimiter="\t")}
fill = json.loads((studio / "results.json").read_bytes())["strengthFillPt"]
assert gpui["again"] == gpui["start"] == gpui["hidden"]
assert gpui["start"][:2] == ("Writing Desk", 1)
assert gpui["panel"][:2] == gpui["shown"][:2] == ("Desk Tools", 2)
assert fill["minimum"] < fill["panel"] < fill["maximum"]
assert fill["tuned"] == fill["shown"] == fill["maximum"]

for theme in ("light", "dark"):
    data = json.loads((source / f"{theme}.json").read_bytes())
    assert data["appearance"] == theme
    roles = data["roles"]
    assert roles["tools"]["panel"] and not roles["desk"]["panel"]
    assert roles["tools"]["level"] > roles["desk"]["level"]
    rows = data["steps"]
    assert [r["step"] for r in rows] == [
        "launch", "open", "again", "minimize", "restore", "tools", "tools again", "tune",
        "close tools", "reopen tools", "dismiss tools", "close desk", "reopen desk"]
    assert len({r["desk"] for r in rows[1:11]}) == 1
    assert "desk" in rows[12] and "desk" not in rows[0] and "desk" not in rows[11]
    assert rows[5]["tools"] == rows[6]["tools"] == rows[7]["tools"]
    assert [i for i, r in enumerate(rows) if "tools" in r] == [5, 6, 7, 9]
    assert [r["strength"] for r in rows if "tools" in r] == [50, 50, 100, 100]
    assert [i for i, r in enumerate(rows) if r.get("minimized")] == [3]
    for i, row in enumerate(rows):
        assert row["key"] == ("catalog" if i in (0, 3, 11) else "desk")
    disabled = sum(not command[key] for row in rows
                   for command in data["controls"][row["controls"]].values()
                   for key in ("enabled", "menuEnabled"))
    print(f"{theme} · {len(rows)} window states · {disabled} disabled toggle readings · activation open")
