"""Replay the offline player on private iPhone and iPad simulators in CI."""
import argparse
import json
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile


REBUILD = "Glassloom rebuilding restored WebGL pipeline"
PROBES = {"Memory": "MemoryRecovery", "RejectedCopy": "RejectedCopy", "LostContext": "LostContext"}
STILLS = ("BeforePull", "AfterPull", "SwiftUIRegular", "SwiftUIMenu", "OrbitFrosted", "OrbitClear",
          "PanelFrosted", "PanelClear", "SingleFrosted", "SingleClear",
          "SwiftUISeek", "SwiftUIFavorite", "SwiftUIQueue", "SwiftUILightSaved",
          "SwiftUILightQueue", "SwiftUILightMenu", "SwiftUILightClear", "SwiftUIDarkClear",
          "PickerForward", "PickerReturn", "PickerTapped", "RepeatEnabled", "RepeatForward", "RepeatReturn",
          "ControlsLight", "ControlsChanged", "ControlsDark", "ControlsReset")


def sim(*args, timeout=60):
    return subprocess.check_output(["xcrun", "simctl", *args], text=True, timeout=timeout).strip()


def select(devices, family):
    # Use the installed device types as templates. Never boot or erase the
    # image's existing devices. Both families use the iOS runtime identifier.
    preferred = {"iPhone": "iPhone-17", "iPad": "iPad-A16"}[family]
    candidates = []
    for runtime, rows in devices.items():
        suffix = runtime.partition(".SimRuntime.iOS-")[2]
        # Match the general iOS 27 runtimes accepted by ci-xcode.py. Hosted
        # images also list device-specific builds such as iOS-27-2-iPhone19-4.
        if not re.fullmatch(r"27(?:-[0-9]+)+", suffix):
            continue
        version = tuple(map(int, suffix.split("-")))
        for row in rows:
            kind = row.get("deviceTypeIdentifier", "")
            model = kind.partition(".SimDeviceType.")[2]
            if row.get("isAvailable", True) and model.startswith(family + "-"):
                candidates.append((version, model == preferred, runtime, kind))
    if not candidates:
        raise RuntimeError(f"No available {family} simulator on iOS 27")
    return max(candidates)[2:]


def live(frame):
    return frame.get("live") and frame["renderer"] in ("WebGPU", "WebGL 2")


def verify_motion(frames, require_glass):
    # Check the journey, not just the committed tab and playback time.
    # Use each device's actual resting geometry, independent of scale.
    portrait = [f for f in frames if f["viewport"][0] < f["viewport"][1] and f.get("finish") == "Frosted"]
    playing = [f for f in portrait if f.get("tab") == "listen" and f.get("lens")]
    queue = [f for f in portrait if f.get("tab") == "queue" and f.get("lens")]
    assert playing and queue, "Missing Playing or Queue geometry"
    rest = playing[0]["thumb"][2]
    lifted = [f for f in playing if f["thumb"][2] > rest + 1]
    assert rest > 0 and lifted, "Seek thumb never lifted"
    assert abs(playing[-1]["thumb"][2] - rest) < 1, "Seek thumb did not settle"
    start, end = playing[0]["lens"], queue[-1]["lens"]
    center = lambda box: box[0] + box[2] / 2
    distance = center(end) - center(start)
    assert abs(distance) > 1 and abs(end[3] - start[3]) < 1, "Tab lens did not settle on Queue"
    crossing = [f for f in playing if f["time"] < queue[0]["time"] and f["lens"][3] > start[3] + 1
                and 0.05 < (center(f["lens"]) - center(start)) / distance < 0.95]
    assert crossing, "No lifted lens between tabs before release"
    if require_glass:
        assert any(live(f) and f.get("thumbLive") for f in lifted), "No live glass on the lifted seek thumb"
        assert any(live(f) and f.get("tabLive") for f in crossing), "No live glass between tabs"


def verify_renderer(trace, *, read_artwork=True):
    # The HTML controls work on the solid fallback too. A completed
    # gesture alone cannot verify the lens, even on a WebGPU-capable host.
    assert trace.get("readArtwork", True) is read_artwork, "Unexpected artwork readback mode"
    if trace["reducedTransparency"] or trace["contrast"]:
        print("Accessibility requested solid controls. Live glass unverified.")
        return False
    frames = trace["frames"]
    for issue in trace.get("graphics", []):
        print("Graphics event", issue)
    assert frames, "No renderer frames saved"
    for finish, landscape in (("Frosted", False), ("Clear", True)):
        visible = [f for f in frames if f["finish"] == finish and not f["open"]
                   and (f["viewport"][0] > f["viewport"][1]) == landscape]
        if not any(map(live, visible)):
            raise AssertionError(f"No live {finish} glass. {frames[-1]['detail']}")
    if not live(frames[-1]):
        raise AssertionError(f"Lost the renderer after rotation. {frames[-1]['detail']}")
    # A successful gesture or visible canvas can still contain a clear
    # buffer or the unchanged photo. Require coverage and optical changes.
    samples = trace.get("pixels", [])
    print("First presentation samples", samples)
    if read_artwork:
        if not any(s["visible"] >= 192 and s.get("changed", 0) >= 32 for s in samples):
            raise AssertionError("No rendered panel over the backdrop")
    else:
        assert all("changed" not in s for s in samples), "Control run read the artwork"
        assert any(s["visible"] >= 192 for s in samples), "No visible panel without artwork readback"
    return True


def verify(trace, *, read_artwork=True):
    frames = trace["frames"]
    # A cold graphics failure can prevent even the first menu gesture.
    # Show its events before an incomplete drag obscures the cause.
    require_glass = verify_renderer(trace, read_artwork=read_artwork)
    assert any(e.get("source") == "touch" and e["type"] == "pointermove" for e in trace["events"])
    for phase in ("portrait", "landscape"):
        assert any(f.get("stable") and (f["viewport"][0] > f["viewport"][1]) == (phase == "landscape")
                   for f in frames), f"No exposed menu rows in {phase}"
    assert any(f.get("finish") == "Frosted" for f in frames)
    assert any(f.get("tab") == "queue" for f in frames)
    assert any(f["viewport"][0] < f["viewport"][1] for f in frames)
    assert any(f["viewport"][0] > f["viewport"][1] for f in frames)
    end = frames[-1]
    assert end["theme"] == "light", "Appearance did not switch"
    assert end["finish"] == "Clear" and not end["open"], "Clear did not commit and dismiss"
    assert end["tab"] == "listen" and float(end["value"]) > 0
    assert frames[0]["favorite"] is False and end["favorite"] is True, "Favorite did not toggle"
    print(trace["agent"], end["renderer"], end["detail"], len(frames), "DOM frames")
    if not trace["reducedMotion"]:
        verify_motion(frames, require_glass)
    else:
        print("Reduce Motion enabled, skipped lift and travel checks")


def verify_launches(out, files, *, single_scale):
    # Always diagnose all launches. A successful control cannot rescue
    # the optical comparison, even if it renders every gesture correctly.
    failures = []
    settings = None
    for name in files:
        print("Checking", name, flush=True)
        try:
            trace = json.loads((out / name).read_bytes())
            assert "readArtwork" in trace, "Missing artwork readback mode"
            display = trace.get("displayScale", trace["scale"])
            current = (display, trace["agent"], trace["reducedMotion"],
                       trace["reducedTransparency"], trace["contrast"])
            if settings is None:
                settings = current
            assert current == settings, "WebKit or accessibility settings changed between launches"
            if single_scale:
                print("Display and requested scale", display, trace["scale"],
                      "Initial canvas changes", trace["sizes"][:4])
                assert display > 1, "Expected a high-density simulator"
            assert trace["scale"] == (1 if name == "single.json" else display), "Unexpected requested scale"
            verify(trace, read_artwork=name != "panel.json")
            if name == "single.json" and not (trace["reducedTransparency"] or trace["contrast"]):
                first = trace["pixels"][0]
                assert not any(e["time"] <= first["time"] for e in trace["graphics"]), \
                    "The 1× startup probe recovered after an error"
                # Reject a 1× panel reached only after a larger allocation.
                initial = trace["sizes"][0]
                assert [initial["artWidth"], initial["artHeight"]] == initial["viewport"], \
                    "Initial artwork allocation exceeded or missed the 1× viewport"
                expected = first["viewport"]
                assert [first["width"], first["height"]] == [first["artWidth"], first["artHeight"]] == expected, \
                    "First panel and artwork must both use one pixel per CSS pixel"
        except (OSError, AssertionError, KeyError, ValueError, IndexError) as error:
            failures.append(f"{name}: {error!r}")
    if failures:
        raise AssertionError("; ".join(failures))


def verify_cold(out):
    verify_launches(out, ["single.json"], single_scale=True)
    trace = json.loads((out / "single.json").read_bytes())
    assert not any(trace[key] for key in ("reducedMotion", "reducedTransparency", "contrast")), \
        "The isolated launch needs live glass and motion to diagnose both drags"
    assert trace["graphics"] == [], "Graphics errors during the isolated launch"


def verify_pair(out, *, single_scale=False):
    files = ["contact.json", "panel.json"]
    if single_scale:
        files.append("single.json")
    verify_launches(out, files, single_scale=single_scale)


def verify_restored_events(events):
    assert [e["message"] for e in events[:2]] == ["webglcontextlost", "webglcontextrestored"]
    if events[2:]:
        # The only permitted extra event is the single bounded setup
        # rebuild, before allocating the recovery draw's backing store.
        warning, = events[2:]
        assert warning["message"] == REBUILD and warning["reason"] == "webgl-pipeline"
        assert warning["detail"] == "WebGL pipeline setup failed (0x501)"
        assert (warning["width"], warning["height"]) == (1, 1)
        assert events[1]["time"] <= warning["time"]


def verify_recovery(trace, fault, *, baseline=False):
    # Require real glass through both orientations, including an optical
    # change relative to the photo and a lifted lens between the tab slots.
    assert trace["displayScale"] == trace["scale"] > 1
    assert fault in PROBES and trace["fault"] == fault
    assert not baseline or fault == "Memory"
    assert not any(trace[prop] for prop in ("reducedMotion", "reducedTransparency", "contrast"))
    verify(trace)
    first, retry = trace["memory"]
    assert first["width"] > first["viewport"][0] and first["height"] > first["viewport"][1]
    assert first["draws"] > 0 and retry["draws"] > 0 and "injected" not in retry
    assert [retry["width"], retry["height"]] == retry["viewport"]
    full = [t for t in retry["textures"] if [t["width"], t["height"]] == retry["viewport"]]
    assert all(t["rgba8"] for t in retry["textures"])
    # The old path allocated its target before the snapshot. The driver
    # fallback must first try the snapshot and then add exactly one target.
    order = ["snapshot" if t["levels"] > 1 else "target" for t in full]
    expected = ["target", "snapshot"] if baseline else ["snapshot"]
    if fault == "RejectedCopy":
        expected.append("target")
    assert order == expected, f"Unexpected recovery texture order {order!r}"
    events = trace["graphics"]
    assert (events[0]["width"], events[0]["height"]) == (first["width"], first["height"])
    if fault == "LostContext":
        verify_restored_events(events)
    else:
        warning = events[0]
        assert warning["message"] == "Glassloom reducing WebGL resolution" and warning["reason"] == "webgl-memory"
        assert warning["detail"] == "WebGL glass pass failed (0x505)"
        if fault == "RejectedCopy":
            assert len(events) == 2 and events[1]["message"] == "Glassloom retrying a full WebGL overlay"
            assert events[1]["reason"] == "WebGL layer copy failed (0x502)"
            assert warning["time"] <= retry["flipped"] <= retry["rejected"] <= events[1]["time"]
        else:
            assert len(events) == 1
    assert len(trace["pixels"]) == 1, "Expected one recovered panel sample"
    sample = trace["pixels"][0]
    assert first["injected"] <= events[0]["time"] <= events[-1]["time"] <= sample["time"]
    assert [sample["width"], sample["height"]] == [sample["artWidth"], sample["artHeight"]] == sample["viewport"]
    assert any(s["width"] > s["height"] and [s["width"], s["height"]] ==
               [s["artWidth"], s["artHeight"]] == s["viewport"] for s in trace["sizes"]), \
        "Missing 1× landscape rendering"
    assert trace["frames"][-1]["renderer"] == "WebGL 2"
    print("WebGL recovery", fault, trace["memory"])


def export_stills(result_bundle, out, stills=STILLS):
    # Keep lossless pixels for optical comparisons. XCTest also attaches
    # unrelated diagnostics, including movies, on failure.
    with tempfile.TemporaryDirectory() as folder:
        attachments = Path(folder) / "attachments"
        subprocess.run(["xcrun", "xcresulttool", "export", "attachments",
                        "--path", result_bundle, "--output-path", attachments],
                       check=True, timeout=60)
        manifest = json.loads((attachments / "manifest.json").read_text())
        for test in manifest:
            for item in test["attachments"]:
                for name in stills:
                    if item["suggestedHumanReadableName"].startswith(name):
                        png = (attachments / item["exportedFileName"]).read_bytes()
                        if png.startswith(b"\x89PNG\r\n\x1a\n"):
                            (out / f"{name}.png").write_bytes(png)


def replay(out, family, runtime, kind, *, faults=(), baseline=False, record_movie=True, cold_single=False):
    stills = [f + name for f in faults for name in ("Frosted", "Clear")] if faults else STILLS
    traces = [f.lower() + ".json" for f in faults] if faults else ["contact.json", "panel.json", "single.json"]

    if cold_single:
        stills = ("SingleFrosted", "SingleClear")
        traces = ["single.json"]

    def check():
        if cold_single:
            return verify_cold(out)
        if not faults:
            return verify_pair(out, single_scale=True)
        for fault, path in zip(faults, traces):
            verify_recovery(json.loads((out / path).read_bytes()), fault, baseline=baseline)

    out.mkdir()
    print(f"{family}: {runtime} / {kind}", flush=True)
    metadata = dict(runtime=runtime, type=kind, recordMovie=record_movie)
    if cold_single:
        metadata["coldSingle"] = True
    (out / "device.json").write_text(json.dumps(metadata))
    device = sim("create", "Orbit " + family, kind, runtime)
    try:
        sim("bootstatus", device, "-b", timeout=420)
        print(f"{family} booted, starting the gesture test", flush=True)
        bundle = Path("build") / (f"{family}-recovery.xcresult" if faults else f"{family}.xcresult")
        if cold_single:
            bundle = Path("build") / f"{family}-cold-single.xcresult"
        runner = ["xcodebuild", "test-without-building", "-scheme", "OrbitWeb",
                  "-resultBundlePath", bundle,
                  "-destination", "id=" + device, "-derivedDataPath", "build",
                  "-parallel-testing-enabled", "NO"]
        if cold_single:
            # A clean process can still inherit a simulator with an exhausted
            # graphics service. Run the 1× case alone on a newly booted device.
            runner.append("-only-testing:OrbitWebTests/Gestures/testOrbitSingleScale")
        else:
            mode = "-only-testing" if faults else "-skip-testing"
            for fault in faults or PROBES:
                runner.append(mode + ":OrbitWebTests/Gestures/testOrbit" + PROBES[fault])
        movie = out / "replay.mp4"
        process = None
        if record_movie:
            process = subprocess.Popen(["xcrun", "simctl", "io", device, "recordVideo", "--codec=h264", movie])
        try:
            # The hosted iPad took 558 s for six passing tests, plus
            # startup and enough result export time to exceed 720 s.
            # Allow Xcode to close the bundle before reading attachments.
            result = subprocess.run(runner, timeout=960)
        finally:
            if process is not None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            # Keep the last recorded interaction even on an XCTest timeout.
            try:
                data = sim("get_app_container", device, "org.cloakyard.glass.orbitweb", "data")
                for name in traces:
                    path = Path(data) / "Documents" / name
                    if path.is_file():
                        (out / name).write_bytes(path.read_bytes())
            except (OSError, subprocess.SubprocessError) as error:
                print(f"{family} trace unavailable: {error!r}", file=sys.stderr)
            try:
                export_stills(bundle, out, stills)
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
                print(f"{family} stills unavailable: {error!r}", file=sys.stderr)
        if result.returncode:
            # A failed native control should not hide the independent WebKit
            # renderer diagnosis in the same simulator session.
            try:
                check()
            except AssertionError as error:
                print(f"{family} WebKit verification failed: {error!r}", file=sys.stderr)
            result.check_returncode()
        if record_movie:
            assert process.returncode == 0 and movie.stat().st_size > 0
        check()
        missing = [name for name in stills if not (out / f"{name}.png").is_file()]
        assert not missing, f"Missing stills {missing}"
    finally:
        subprocess.run(["xcrun", "simctl", "shutdown", device], check=False)
        sim("delete", device)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory", action="append_const", dest="faults", const="Memory",
                        help="test 1× recovery from an injected WebGL memory error")
    parser.add_argument("--baseline", action="store_true",
                        help="with --memory, require the previous player's separate overlay")
    parser.add_argument("--reject", action="append_const", dest="faults", const="RejectedCopy",
                        help="also reject the flipped copy during 1× recovery")
    parser.add_argument("--loss", action="append_const", dest="faults", const="LostContext",
                        help="lose and restore the context before frame confirmation")
    parser.add_argument("--cold-single", action="store_true",
                        help="diagnose the 1× player alone on a fresh simulator without recording")
    parser.add_argument("--no-movie", action="store_true",
                        help="omit concurrent video encoding and keep every trace, still and optical check")
    parser.add_argument("families", nargs="*")
    args = parser.parse_args()
    if args.baseline and args.faults != ["Memory"]:
        parser.error("--baseline requires --memory alone")
    if args.cold_single and args.faults:
        parser.error("--cold-single cannot be combined with injected faults")
    output = Path("memory-captures" if args.faults else "captures")
    if args.cold_single:
        output = Path("cold-captures")
    output.mkdir()
    (output / "runtimes.txt").write_text(sim("list", "runtimes"))
    devices = json.loads(sim("list", "devices", "available", "--json"))["devices"]
    failed = []
    for family in args.families or ("iPhone", "iPad"):
        if family not in ("iPhone", "iPad"):
            sys.exit("Expected iPhone or iPad")
        try:
            replay(output / family, family, *select(devices, family), faults=args.faults,
                   baseline=args.baseline, record_movie=not (args.no_movie or args.cold_single),
                   cold_single=args.cold_single)
        except Exception as error:
            print(f"{family} failed: {error!r}", file=sys.stderr)
            failed.append(family)
    if failed:
        sys.exit("Failed WebKit replay on " + ", ".join(failed))
