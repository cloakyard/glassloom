"""Regrade the Metal pause studies and build a portable, offline inspection page."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import idle_frames
import ordered_depth
from frame_study import p95


def gaps(trace, run):
    """One interval per pair of consecutive first-visible measured positions."""
    assert run["order_valid"], "Cannot plot ambiguous presentation order"
    first = {}
    for row in trace["drawables"]:
        i = int(-row["x"] / trace["scale"])
        if i > 24 and row["presented"]:
            first[i] = min(first.get(i, row["presented"]), row["presented"])
    times = [first[i] for i in sorted(first)]
    assert len(times) == run["presented"]
    intervals = [b-a for a, b in zip(times, times[1:])]
    if intervals:
        assert p95([abs(t - 1000/run["target_hz"]) for t in intervals]) == run["gap_error_p95_ms"]
    ticks = [max(1, int(t * 120 / 1000 + .5)) for t in intervals]
    if run["target_hz"] == 60:
        assert (ticks.count(1), ticks.count(2), sum(t >= 3 for t in ticks)) == (
            run["short_gaps"], run["nominal_gaps"], run["long_gaps"])
    return ticks


def endpoint(trace, run):
    """Encode times relative to the final handler. Null means visibility is unknown."""
    start = trace["updates"][-1][1]
    rows = [r for r in trace["drawables"] if -r["x"] == 144 * trace["scale"]]
    shown = min((r["presented"] for r in rows if r.get("presented")), default=None)
    if not run["order_valid"]:
        shown = None
    tail = [r for r in rows if shown is not None and r["encoded"] > shown]
    if shown is not None:
        assert len(tail) == run["post_display_repeats"]
        assert round(sum(r["gpu_ms"] for r in tail), 3) == run["post_display_gpu_ms"]
    return dict(shown=round(shown-start, 3) if shown is not None else None,
                encodes=[round(r["encoded"]-start, 3) for r in rows])


def collect(folder, report, cases, study, groups):
    assert json.loads((folder / "results.json").read_text()) == report, f"Stale report in {folder}"
    for row, case in zip(report["runs"], cases, strict=True):
        name, order, width, _, rate = case[:5]
        trial = case[-1]
        group = groups.setdefault(f"{width}-{rate}-{order}", {})
        if study == "resumes":
            data = row["resumes"]
        else:
            trace = json.loads((folder / name).read_text())
            if study == "cadence":
                data = dict(row, ticks=gaps(trace, row))
            else:
                data = dict(row, **endpoint(trace, row))
        group.setdefault(study, {})[trial] = data


def build(idle=HERE.parent / "idle"):
    cadence = ordered_depth.verify(HERE, cadence=True)
    groups = {}
    collect(HERE, cadence, ordered_depth.cadence_sequence(), "cadence", groups)
    for study in ("idle", "resumes"):
        for root in (idle, idle / "early"):
            folder = root if study == "idle" else root / "resumes"
            report = idle_frames.verify(folder, resumes=study == "resumes")
            assert report["conditions"] == cadence["conditions"], "Changed display or environment"
            if root == idle:
                baseline = report["probes"]["before"]
                collect(folder, report, idle_frames.sequence(), study, groups)
            else:
                assert report["probes"]["before"] == baseline, "Different baseline probe"
                assert json.loads((folder / "results.json").read_text()) == report
                if study == "resumes":
                    for row in report["runs"]:
                        if row["build"] == "after":
                            key = f'{row["width"]}-{row["target_hz"]}-{row["order"]}'
                            groups[key][study]["early"] = row["resumes"]
    assert len(groups) == 8 and all("early" in g["resumes"] for g in groups.values())
    payload = json.dumps(dict(groups=groups, env=cadence["conditions"]), allow_nan=False, separators=(",", ":"))
    output = ROOT / "target/metal-pauses.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text((HERE / "review.html").read_text().replace("TRACE_DATA", payload.replace("<", r"\u003c")))
    print(output)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    build()
