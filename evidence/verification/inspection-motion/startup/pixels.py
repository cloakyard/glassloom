"""Compare two inspectors with identical Inbox and Web sources at rest and after lift."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

swipe = json.loads(Path(__file__).resolve().parents[1].joinpath("replay.jsonl").read_text().splitlines()[0])
commands = [{"op": "snapshot"}, swipe, {"op": "wait", "ms": 500}, {"op": "snapshot"}, {"op": "quit"}]
script = "".join(json.dumps(dict(op, id=i)) + "\n" for i, op in enumerate(commands, 1))


def capture(root, mode):
    hardware = mode == "hardware"
    output = subprocess.check_output([
        "node", "site/scripts/inspect.mjs", "drive", "app/inbox",
        "--renderer", "webgpu" if hardware else mode,
        "--adapter", "hardware" if hardware else "software",
        "--viewport", "390x520", "--capture", "never",
    ], cwd=root, input=script, text=True, timeout=45)
    rows = list(map(json.loads, output.splitlines()))
    if hardware:
        assert not rows[0]["adapter"]["isFallbackAdapter"]
    assert next(n for n in rows[4]["tree"]["nodes"] if n["id"] == "iris")["expanded"]
    frames = [root / rows[i]["artifacts"][0]["path"] for i in (1, 4)]
    return rows[0]["build"], frames


for mode in ("webgl", "opaque", "webgpu", "hardware"):
    old, before = capture(Path(sys.argv[1]), mode)
    new, after = capture(Path.cwd(), mode)
    assert old == new
    for state, a, b in zip(("rest", "open"), before, after):
        with Image.open(a) as left, Image.open(b) as right:
            assert left.size == right.size == (780, 1040)
            diff = ImageChops.difference(left.convert("RGB"), right.convert("RGB"))
        r, g, b = diff.split()
        hist = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()
        print(json.dumps(dict(mode=mode, state=state, build=old,
                              mean=round(sum(ImageStat.Stat(diff).mean) / 3, 5),
                              maximum=max(x for x, n in enumerate(hist) if n),
                              changed=sum(hist[1:]), over8=sum(hist[9:]))), flush=True)
