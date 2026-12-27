"""Explain rejected layer traces without changing the presentation checks."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
check = runpy.run_path(str(SCRIPTS / "check-layer-reuse.py"))
check_budget = runpy.run_path(str(SCRIPTS / "frame_study.py"))["check_budget"]


def order(presentations):
    # A single timestamp can name multiple scenes. Compare each member only
    # with strictly earlier groups, even when a warm-up scene reappears.
    groups = defaultdict(set)
    for timestamp, scene in presentations:
        groups[timestamp].add(scene)
    ties, stale, last = [], [], []
    high = 0
    for stamp in sorted(groups):
        last = sorted(groups[stamp])
        if len(last) > 1:
            ties.append(last)
        stale.extend([scene, high] for scene in last if scene < high)
        high = max(high, last[-1])
    return dict(distinct_times=len(groups), tied_scene_sets=ties,
                stale_vs_prior_high=stale, warmup_after_measured=sum(
                    scene <= 24 < prior for scene, prior in stale),
                last_positive_scene_set=last)


def counts(rows):
    positive = {i for i, stamp in rows if stamp}
    return dict(submissions=len(rows), distinct_submitted=len({i for i, _ in rows}),
                distinct_positive=len(positive), positive_callbacks=sum(bool(t) for _, t in rows),
                zero_callbacks=sum(t == 0 for _, t in rows), missing=sum(t is None for _, t in rows))


def outcome(fn, *args, **opts):
    try:
        return None, fn(*args, **opts)
    except AssertionError as error:
        # A new or malformed input must not silently become another rejection.
        if str(error) not in {"Distinct scenes share a presentation timestamp",
                              "Last update never reached the display", "Too few presentations"}:
            raise
        return str(error), None


def diagnostic(path, hz, recreate):
    raw = path.read_text()
    trace = json.loads(raw)
    failure, graded = outcome(check["grade"], trace, 1920, 24, "independent", hz, wheel=True)
    reason, result = outcome(check["measure"], trace, hz, recreate=recreate)
    assert failure == reason
    check["check_focus"](path)
    # grade() stops before the lifetime checks on six traces. Check the
    # original rows and counters separately, without repairing any clocks.
    layer = trace["layer"]
    assert layer["requests"] == layer["callbacks"] == 144
    assert layer["created"] == layer["dropped"] == (144 if recreate else 0)
    assert layer["live_start"] == layer["live_end"] == 1
    starts = {i: t for i, t, _ in trace["updates"]}
    assert [i for i, _ in trace["wheel_queued"]] == list(starts)
    assert all(0 <= t <= starts[i] and (i == 1 or starts[i-1] < t) for i, t in trace["wheel_queued"])
    assert trace["end"] - starts[144] >= 2490
    drawables = trace["drawables"]
    assert all(a["encoded"] <= b["encoded"] for a, b in zip(drawables, drawables[1:]))
    assert {(d["lenses"], d["copies"], d["copied_pixels"]) for d in drawables} == {(24, 8, 884736)}
    assert all(type(d["transaction"]) is bool for d in drawables)
    assert sum(d["transaction"] for d in drawables) == 144
    idle = sum(d["encoded"] >= trace["end"] - 1000 for d in drawables)
    assert idle == 0
    rows = [(int(-d["x"] / trace["scale"]), d.get("presented")) for d in drawables]
    measured = counts([(i, t) for i, t in rows if i > 24])
    measured["unseen"] = 120 - measured["distinct_positive"]
    assert measured["distinct_submitted"] == 120
    transactions = [(i, t) for (i, t), d in zip(rows, drawables) if d["transaction"]]
    assert sorted(i for i, _ in transactions) == list(range(1, 145))
    transaction = counts([(i, t) for i, t in transactions if i > 24])
    budget = None
    if graded:
        assert result["presented"] == measured["distinct_positive"] == 120
        try:
            check_budget([graded])
        except SystemExit as error:
            assert "Metal frame budget missed" in str(error)
            budget = dict(failed=True, over_budget=graded["over_budget"])
        else:
            raise AssertionError("Unexpected budget result")
    return check["environment"](trace), dict(
        path=path.relative_to(HERE).as_posix(), sha256=sha256(raw.encode()).hexdigest(),
        grade_failure=failure, measure_failure=reason, budget=budget, layer=layer,
        all_updates=counts(rows), measured=measured, measured_transactions=transaction,
        idle_submissions=idle, final_scene=counts([(i, t) for i, t in rows if i == 144]),
        order=order((t, i) for i, t in rows if t))


def report():
    runs, environment = [], None
    for batch in ("forward", "reverse"):
        for hz in (60, 120):
            policies = ["recreate", "reuse"]
            if (hz == 120) != (batch == "reverse"):
                policies.reverse()
            for policy in policies:
                path = HERE / batch / f"{policy}-{hz}.json"
                current, row = diagnostic(path, hz, policy == "recreate")
                if environment is None:
                    environment = current
                assert environment == current
                runs.append(row)
    return dict(revision="e94c081d33af89d484379b38e601a774c1b6d7de",
                probe_sha256="983c8600f0f6589d7d16d7f33108616176560799c2e91e615b14ee891bd78241",
                environment=environment, decision="reject", warmup=24, runs=runs)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    # Synthetic check: tie order is immaterial, but a later warm-up flashback counts.
    tied = order([(2, 31), (1, 30), (2, 32), (3, 24), (3, 24)])
    assert tied == order([(2, 32), (2, 31), (3, 24), (1, 30)])
    assert tied["tied_scene_sets"] == [[31, 32]]
    assert tied["stale_vs_prior_high"] == [[24, 32]] and tied["warmup_after_measured"] == 1
    print(json.dumps(report(), indent=2))
