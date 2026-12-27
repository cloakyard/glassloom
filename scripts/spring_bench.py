"""Time scalar position and velocity queries against SwiftUI on macOS or a booted iOS 27 simulator."""
import argparse
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("reference/interaction/SpringSamples.swift", "reference/interaction/SpringBench.swift",
           "crates/glassloom/src/spring.rs", "scripts/spring_bench.rs")
METHODS = {"g": "glassloom", "u": "swift_update", "q": "swift_queries"}
# All six permutations twice. Swap which fused API runs first each round.
ORDERS = ("guq", "qug", "gqu", "uqg", "qgu", "ugq") * 2
WARMUP, PASSES = 8, 128
N = 2480


def inputs(slider=False):
    if slider:
        # Keep the same number of independent inputs, outputs and passes.
        # Sample at 240 Hz through the edit deadline (covers 60/120 Hz too)
        # plus 15 between-tick interruptions. No terminal snap in a solver test.
        times = [i/240 for i in range(109)] + [(i + .25)/120 for i in range(1, 46, 3)]
        for sign in (1, -1):
            for speed, applied in ((180, 1), (204, 1), (240, 1), (270, 5), (10/.033, 10)):
                for t in times:
                    yield .35, 0, 0, sign*(speed*.099 - applied), sign*speed*.25, t
            for speed in (60, 70, 80, 90, 95):
                for t in times:
                    yield .45, 0, 0, 0, sign*speed, t
        return
    omega = math.hypot(8.4, 9.2)
    for period, bounce in ((.35, 0), (.5, .15), (.35, .3), (math.tau/omega, 1-8.4/omega), (.245, .9)):
        for start, end, velocity in ((32, 4, 0), (4, 32, 75), (44, 0, 320), (0, 0, -90)):
            for time in [i/120 for i in range(121)] + [.093, .147, 2.]:
                yield period, bounce, start, end, velocity, time


def errors(data, slider=False):
    maxima = {name: [0., 0.] for name in METHODS.values()}
    for index, (line, expected) in enumerate(zip(data.splitlines(), inputs(slider), strict=True)):
        row = list(map(float, line.split()))
        assert len(row) == 14 and all(map(math.isfinite, row)), f"Invalid output at {index}"
        assert all(math.isclose(a, b, rel_tol=1e-14, abs_tol=1e-14)
                   for a, b in zip(row[:6], expected)), f"Wrong sample at {index}"
        for offset, name in enumerate(METHODS.values()):
            x, v = row[8+2*offset:10+2*offset]
            dx, dv = abs(x-row[6]), abs(v-row[7])
            assert dx < 1e-6 and dv < 2e-5, f"{name} diverged at {index}"
            maxima[name][0] = max(maxima[name][0], dx)
            maxima[name][1] = max(maxima[name][1], dv)
    return {k: dict(position_pt=x, velocity_pt_s=v) for k, (x, v) in maxima.items()}


def summary(capture, data):
    workload = capture.get("workload", "general")
    assert workload in ("general", "slider"), "Unknown spring workload"
    checks = errors(data, workload == "slider")
    assert capture["warmup"] == WARMUP and capture["passes"] == PASSES
    rounds = capture["rounds"]
    for row, order in zip(rounds, ORDERS, strict=True):
        assert row["order"] == [METHODS[c] for c in order], "Changed launch order"
        assert set(row["wall_ns"]) == set(METHODS.values())
        assert all(type(n) == int and n > 0 for n in row["wall_ns"].values()), "Invalid wall time"

    def stats(values):
        return dict(minimum=round(min(values), 4), median=round(median(values), 4),
                    maximum=round(max(values), 4))

    per_sample = {name: stats([r["wall_ns"][name]/(PASSES*N) for r in rounds])
                  for name in METHODS.values()}
    paired = {}
    for name in ("swift_update", "swift_queries"):
        ratios = [r["wall_ns"][name]/r["wall_ns"]["glassloom"] for r in rounds]
        first = [r["order"].index("glassloom") < r["order"].index(name) for r in rounds]
        paired[name] = dict(all_pairs=stats(ratios),
                            glassloom_first=stats([v for v, flag in zip(ratios, first) if flag]),
                            swift_first=stats([v for v, flag in zip(ratios, first) if not flag]),
                            glassloom_faster=sum(ratio > 1 for ratio in ratios),
                            tied=sum(ratio == 1 for ratio in ratios))
    digest = sha256(json.dumps(capture, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(capture_sha256=digest, samples_sha256=sha256(data).hexdigest(), distinct_inputs=N,
                max_abs_error=checks, timed_samples_per_method=N*PASSES*len(rounds),
                ns_per_sample=per_sample, paired_swift_over_glassloom=paired)


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def simulator_info(udid):
    devices = json.loads(command("xcrun", "simctl", "list", "devices", "booted", "-j"))["devices"]
    for runtime, entries in devices.items():
        for device in entries:
            if device["udid"] == udid and ".SimRuntime.iOS-27-" in runtime:
                systems = json.loads(command("xcrun", "simctl", "list", "runtimes", "-j"))["runtimes"]
                build = next(s["buildversion"] for s in systems if s["identifier"] == runtime)
                return dict(runtime=runtime, build=build, device=device["deviceTypeIdentifier"])
    raise ValueError("Expected a booted iOS or iPadOS 27 simulator")


def compile_probe(work, simulator):
    sdk = "iphonesimulator" if simulator else "macosx"
    env = dict(os.environ, SDKROOT=command("xcrun", "--sdk", sdk, "--show-sdk-path"))
    swift = ["xcrun", "swiftc", "-O", "-whole-module-optimization", "-sdk", env["SDKROOT"]]
    # Resolve the checkout's toolchain before entering the temporary build directory.
    compiler = Path(command("rustc", "--print", "sysroot")) / "bin/rustc"
    rust = [compiler, "--edition=2024", "-O"]
    if simulator:
        env["IPHONEOS_DEPLOYMENT_TARGET"] = "27.0"
        swift += ["-target", "arm64-apple-ios27.0-simulator"]
        rust += ["--target", "aarch64-apple-ios-sim"]
    samples, native, spring, driver = [ROOT / name for name in SOURCES]
    for cmd in (
        [*swift, samples, "-o", "samples"],
        [*swift, "-emit-library", "-module-name", "SpringBench", native, "-o", "libspringbench.dylib",
         "-Xlinker", "-install_name", "-Xlinker", "@rpath/libspringbench.dylib"],
        [*rust, "-Adead_code", "--crate-type=rlib", "--crate-name=glassloom_spring", spring],
        [*rust, "--extern", "glassloom_spring=libglassloom_spring.rlib", "-Lnative=.", "-ldylib=springbench",
         "-Clink-arg=-Wl,-rpath,@executable_path", driver, "-o", "probe"],
    ):
        subprocess.run(cmd, cwd=work, env=env, check=True)


def run(work, simulator, smoke, slider=False):
    host = dict(cpu=command("sysctl", "-n", "machdep.cpu.brand_string"),
                os=command("sw_vers", "-productVersion"), build=command("sw_vers", "-buildVersion"),
                xcode=command("xcodebuild", "-version"), swiftc=command("xcrun", "swiftc", "-version"),
                rustc=command("rustc", "--version"))
    target = simulator_info(simulator) if simulator else dict(runtime="macOS")
    prefix = ["xcrun", "simctl", "spawn", simulator] if simulator else []
    compile_probe(work, simulator)
    options = []
    if slider:
        matrix = work / "slider.txt"
        matrix.write_text("".join(" ".join(map(str, row)) + "\n" for row in inputs(True)))
        options = ["--slider", matrix]
    rows = command(*prefix, work / "samples", *options).splitlines()
    input_path = work / "inputs.txt"
    input_path.write_text("\n".join(rows) + "\n")
    orders = () if smoke else ORDERS
    stamp = datetime.now(timezone.utc).isoformat()
    lines = command(*prefix, work / "probe", input_path, str(WARMUP), str(PASSES), *orders).splitlines()
    rounds = []
    result = iter(lines)
    for order in orders:
        timings = {}
        for key in order:
            label, ns = next(result).split()
            assert label == key
            timings[METHODS[key]] = int(ns)
        rounds.append(dict(order=list(timings), wall_ns=timings))
    data = "".join(f"{a} {b}\n" for a, b in zip(rows, result, strict=True)).encode()
    ids = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}
    binaries = {name: sha256((work / name).read_bytes()).hexdigest()
                for name in ("samples", "libspringbench.dylib", "probe")}
    capture = dict(host=host, target=target, sources_sha256=ids, binaries_sha256=binaries, utc=stamp,
                   warmup=WARMUP, passes=PASSES, rounds=rounds)
    if slider:
        capture["workload"] = "slider"
        capture["sources_sha256"]["scripts/spring_bench.py"] = sha256(Path(__file__).read_bytes()).hexdigest()
    return capture, data


def verify(root):
    return summary(json.loads((root / "capture.json").read_text()),
                   gzip.decompress((root / "samples.txt.gz").read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", help="new capture directory or existing archive")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--capture", action="store_true")
    action.add_argument("--check-recorded", action="store_true")
    action.add_argument("--smoke", action="store_true", help="build and check the outputs without timing")
    parser.add_argument("--slider", action="store_true",
                        help="capture the slider release workload (automatically detected for recordings)")
    parser.add_argument("--simulator", metavar="UDID", help="run on a booted arm64 iPhone or iPad simulator")
    args = parser.parse_args()
    if (args.root is None) != args.smoke or args.simulator and args.check_recorded:
        parser.error("Use a directory with --capture or --check-recorded, and no directory with --smoke")
    if args.check_recorded:
        if args.slider and json.loads((args.root / "capture.json").read_text()).get("workload") != "slider":
            parser.error("Expected a slider spring recording")
        report = verify(args.root)
        assert report == json.loads((args.root / "results.json").read_text()), "Changed spring measurements"
    else:
        if args.root and args.root.exists():
            parser.error("Choose a new output directory")
        with tempfile.TemporaryDirectory() as path:
            capture, data = run(Path(path), args.simulator, args.smoke, args.slider)
        if args.smoke:
            print(capture["target"], errors(data, args.slider))
            return
        report = summary(capture, data)
        args.root.mkdir(parents=True)
        (args.root / "capture.json").write_text(json.dumps(capture, indent=2) + "\n")
        (args.root / "samples.txt.gz").write_bytes(gzip.compress(data, mtime=0))
        (args.root / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Checked {N} inputs and {len(ORDERS)} rounds")
    print("Median ns per sample", {k: row["median"] for k, row in report["ns_per_sample"].items()})


if __name__ == "__main__":
    main()
