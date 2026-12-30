"""Compare the dock release paths and count exponential evaluations on the Web."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


def read(path):
    return map(json.loads, path.read_text().splitlines())


def compare(before, after):
    for left, right in zip(read(before), read(after), strict=True):
        rows = [left.pop("traces"), right.pop("traces")]
        assert left == right
        counts = [[sample.pop("exponentials") for sample in row] for row in rows]
        assert rows[0] == rows[1], left
        frames = [len(sample["path"]) for sample in rows[0]]
        digest = sha256(json.dumps(rows[0], separators=(",", ":"), sort_keys=True).encode()).hexdigest()
        yield dict(left, before=counts[0], after=counts[1], frames=frames, matched_sha256=digest)


def verify(rows):
    matrix, work = Counter(), Counter()
    for row in rows:
        group = row["engine"], row["width"], row["picker"], row["mirror"]
        assert row["skip"] == row["mirror"]
        assert row["frames"] == [142 if row.get("drift") else 73] * 2
        assert len(bytes.fromhex(row["matched_sha256"])) == 32
        case = {k: row[k] for k in ("time", "cancel", "reduce", "spring", "selected", "drift") if k in row}
        matrix[group, json.dumps(case, sort_keys=True)] += 1
        for old, new, count in zip(row["before"], row["after"], row["frames"], strict=True):
            assert 0 <= new <= old
            if row.get("reduce"):
                assert new == old == 0
            else:
                assert new < old
            work.update(before=old, after=new, frames=count, trials=1, improved=int(new < old))
    expected = set(product(("chromium", "webkit", "firefox"), (390, 820), (False, True), (False, True)))
    cases = {case for _, case in matrix}
    assert len(cases) == 10 and matrix == Counter(product(expected, cases))
    print(dict(work))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    if not __debug__ or (len(args.files) != 2 and (args.files or args.save)):
        parser.error("Run without -O. Provide both --work captures to compare or save.")
    recorded = Path(__file__).with_name("paired.jsonl")
    result = list(compare(*args.files) if args.files else read(recorded))
    verify(result)
    if args.save:
        recorded.write_text("".join(json.dumps(item, separators=(",", ":")) + "\n" for item in result))
