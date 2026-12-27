"""Generate an offline per-update comparison of the saved window traces."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from path_frames import sequence, verify
from compact_frames import verify as verify_layout


def samples(trace):
    first = {}
    starts = {i: t for i, t, _ in trace["updates"]}
    for r in trace["drawables"]:
        i = -r["x"] / trace["scale"]
        if i > 24 and r["presented"] and (i not in first or first[i]["presented"] > r["presented"]):
            first[i] = r
    queued = dict(trace["wheel_queued"])
    points = []
    for i in range(25, 145):
        r = first[i]
        points.append([round(v, 5) for v in (
            r["path_encode_ms"], r["gpu_ms"], r["drawable_wait_ms"],
            r["presented"] - r["gpu_end"], r["presented"] - starts[i],
            starts[i] - queued[i], r["presented"] - queued[i],
        )])
    return points


def study(root, expected_after, *, compact=False):
    report = verify_layout(root) if compact else verify(root)
    assert report == json.loads((root / "results.json").read_text())
    payload = {}
    for case, row in zip(sequence(), report["runs"], strict=True):
        assert row["msaa_storage"] == (2 if not compact and row["build"] == "before" else expected_after)
        file = case[0]
        trace = json.loads((root / file).read_text())
        payload[file[:-5]] = {**row, "samples": samples(trace)}
    return payload, report


def build():
    full, combined = study(HERE, 3)
    isolated, storage = study(HERE / "targets", 3)
    uploads, geometry = study(HERE / "uploads", 2)
    layout, packed = study(HERE.parent / "compact-paths", 3, compact=True)
    assert packed["conditions"] == combined["conditions"] == storage["conditions"] == geometry["conditions"]
    # Three binary pairs must form the same triangle in both launch orders.
    assert combined["probes"]["before"] == geometry["probes"]["before"]
    assert combined["probes"]["after"] == storage["probes"]["after"]
    assert geometry["probes"]["after"] == storage["probes"]["before"]
    assert packed["probes"]["before"] == combined["probes"]["after"]
    assert packed["probes"]["after"] not in {*combined["probes"].values(), *geometry["probes"].values()}
    for name in full:
        for key in ("paths", "vertices", "lenses", "copies", "pixels_per_draw", "resolve_bytes"):
            assert full[name][key] == isolated[name][key] == uploads[name][key] == layout[name][key]
    payload = dict(full=full, isolated=isolated, uploads=uploads, compact=layout)
    target = ROOT / "target/path-performance.html"
    target.parent.mkdir(exist_ok=True)
    data = json.dumps(payload, allow_nan=False, separators=(",", ":"))
    target.write_text((HERE / "review.html").read_text().replace("TRACE_DATA", data))
    print(target)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    build()
