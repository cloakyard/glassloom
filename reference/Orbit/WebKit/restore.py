"""Exercise Orbit's transient iPhone viewport during the first WebGL draw."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time

from replay import REBUILD, sim, verify_restored_events

APP = "org.cloakyard.glass.orbitweb"
PRODUCT = Path("build/Build/Products/Debug-iphonesimulator/OrbitWeb.app")
SOLID = "Glassloom switched to an opaque surface"


def launch(device, source, flags):
    # Remove only the previous record in this disposable simulator. A later
    # process must produce its own trace and complete a fresh panel read.
    source.unlink(missing_ok=True)
    sim("launch", device, APP, *flags)
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if source.is_file():
                record = json.loads(source.read_bytes())
                faults = record["graphics"][2:] if flags else record["graphics"]
                expected = SOLID if "-manualRetry" in flags else REBUILD
                if (record["pixels"] or len(faults) > 1 or
                        (faults and (not flags or faults[0]["message"] != expected))):
                    return record
            time.sleep(0.1)
        raise RuntimeError("No recovered panel or diagnostic after 30 seconds")
    finally:
        sim("terminate", device, APP)


def check_panel(record):
    assert record["readArtwork"] and record["scale"] == record["displayScale"] == 3
    assert len(record["pixels"]) == 1, f"Expected one panel sample. Events {record['graphics']!r}"
    panel = record["pixels"][0]
    assert [panel["artWidth"], panel["artHeight"]] == [panel["width"], panel["height"]]
    assert panel["visible"] >= 192 and panel["changed"] >= 32
    return panel


def verify(record, inspect, manual):
    assert len(record["memory"]) == 2, f"Expected two backing sizes. Events {record['graphics']!r}"
    first, retry = record["memory"]
    assert first["viewport"] == [402, 778] and first["draws"] > 0 and first["injected"] > 0
    assert [first["width"], first["height"]] == [1136, 2199]
    assert record["fault"] == "LostContext"
    state = first["restore"]
    assert state["trace"] is inspect
    assert state["restored"] == [402, 874], f"Viewport at restoration {state['restored']!r}"
    verify_restored_events(record["graphics"][:2] if manual else record["graphics"])
    panel = check_panel(record)
    assert record["graphics"][1]["time"] <= panel["time"]
    assert [panel["width"], panel["height"]] == panel["viewport"] == [402, 874]
    assert [retry["width"], retry["height"]] == retry["viewport"] == [402, 874]
    assert retry["draws"] > 0 and len(retry["textures"]) == 2
    extra = record["graphics"][2:]
    if extra:
        event, = extra
        if manual:
            assert event["message"] == SOLID and event["reason"] == "webgl-pipeline"
            assert event["detail"] == "WebGL glass pass failed (0x501)"
            assert (event["width"], event["height"]) == (1, 1)
        assert state["relinked"] == 2 and state["attemptsBeforeLink"] == 1
        assert ("retry" in state) is manual
        assert event["time"] <= state.get("retry", panel["time"]) <= panel["time"]
    else:
        assert "retry" not in state and "relinked" not in state
    if inspect:
        calls = state["calls"]
        assert calls[0][0] == "restored" and calls[-1][0] == "driverCheck"
        assert any(c[0] == "linkProgram" for c in calls)
        # The sampled code and the one relayed to the driver's caller.
        assert [c[2] for c in calls if c[2]] == ([0x501, 0x501] if extra else [])
        assert calls[-1][2] == (0x501 if extra else 0)


def summarize(record):
    first = record["memory"][0]
    state = first["restore"]
    calls = state.get("calls", [])
    error = next((i for i, call in enumerate(calls) if call[2]), None)
    return dict(trace=state["trace"], viewport=first["viewport"], initial=[first["width"], first["height"]],
                injected=first["injected"], events=record["graphics"], whenLost=state.get("lost"),
                whenRestored=state.get("restored"), checks=len(calls),
                firstErrorWindow=calls[max(0, error-2):error+2] if error is not None else [],
                errors=[c for c in calls if c[2]], pixels=record["pixels"], retry=state.get("retry"),
                relinked=state.get("relinked"), attemptsBeforeLink=state.get("attemptsBeforeLink"))


def run(device, out, pairs, manual):
    sim("bootstatus", device, "-b", timeout=420)
    sim("install", device, str(PRODUCT))
    docs = Path(sim("get_app_container", device, APP, "data")) / "Documents"
    control = launch(device, docs / "contact.json", [])
    (out / "control.json").write_text(json.dumps(control))
    panel = check_panel(control)
    assert not control["graphics"] and "fault" not in control
    assert panel["width"] > panel["viewport"][0] and panel["height"] > panel["viewport"][1]
    failed, reports = [], []
    for index in range(2 * pairs):
        inspect = index % 2 == 1
        flags = ["-LostContext", "-resizeLoss"]
        if inspect:
            flags.append("-traceRestore")
        if manual:
            flags.append("-manualRetry")
        record = launch(device, docs / "lostcontext.json", flags)
        (out / f"{index:02}.json").write_text(json.dumps(record))
        report = summarize(record)
        reports.append(report)
        print(index, "traced" if inspect else "plain", report["whenLost"], report["whenRestored"],
              report["errors"], report["relinked"], report["pixels"], flush=True)
        try:
            verify(record, inspect, manual)
        except (AssertionError, IndexError, KeyError, ValueError) as error:
            failed.append(f"{index}: {error!r}")
    info = json.loads((out / "device.json").read_bytes())
    result = dict(**info, manual=manual, control=panel, reports=reports, failures=failed)
    (out / "restore.json").write_text(json.dumps(result, indent=2) + "\n")
    if failed:
        raise AssertionError(", ".join(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=3, help="pairs of untraced and traced launches")
    parser.add_argument("--manual-retry", action="store_true",
                        help="use the original player's Retry button once after a restored setup 0x501")
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    out = Path("restore-captures")
    out.mkdir()
    runtime = "com.apple.CoreSimulator.SimRuntime.iOS-27-3"
    kind = "com.apple.CoreSimulator.SimDeviceType.iPhone-17"
    hashes = {name: sha256((PRODUCT / name).read_bytes()).hexdigest()
              for name in ("Orbit.html", "memory.js", "restore.js", "observe.js")}
    (out / "device.json").write_text(json.dumps(dict(runtime=runtime, type=kind, sha256=hashes)))
    device = sim("create", "Orbit iPhone Restore", kind, runtime)
    try:
        run(device, out, args.pairs, args.manual_retry)
    finally:
        try:
            sim("shutdown", device)
        finally:
            sim("delete", device)
