"""Run a packaged Web fixture in an isolated WKWebView with simulator touch input."""
from contextlib import contextmanager
import argparse
import functools
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

SOURCE = Path(__file__).resolve().parents[1] / "reference/search-web"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-27-3"
MODELS = ("iPhone-17", "iPad-A16")


def stage_module(package, dest):
    if (package / "SHA256SUMS").is_file():
        subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=package,
                       check=True, stdout=subprocess.DEVNULL)
    module, = (item for item in package.glob("glassloom-*") if item.is_dir())
    shutil.copytree(module, dest)
    return module.name


@contextmanager
def host(source, fixture, *, app="SearchWeb.swift"):
    """Serve only the staged page. Keep each simulator's last complete trace."""
    traces = []

    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            if self.path != "/trace" or not 0 < length <= 262144:
                self.send_error(400)
                return
            trace = json.loads(self.rfile.read(length))
            traces.append(trace)
            self.send_response(204)
            self.end_headers()

    handler = functools.partial(Handler, directory=source / "pages")
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        shutil.copyfile(SOURCE / "project.yml", source / "project.yml")
        swift = (SOURCE / app).read_text().replace(":PORT/", f":{server.server_port}/")
        (source / "SearchWeb.swift").write_text(swift)
        shutil.copyfile(SOURCE / fixture, source / "SearchWebTests.swift")
        subprocess.run(["xcodegen", "generate"], cwd=source, check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield traces
        finally:
            server.shutdown()


def sim(*args):
    return subprocess.check_output(["xcrun", "simctl", *args], text=True, timeout=180).strip()


def capture(model, source, out, traces, *, name, condition=None, inspect_device=None):
    traces.clear()
    device = sim("create", "Glassloom " + name, "com.apple.CoreSimulator.SimDeviceType." + model, RUNTIME)
    try:
        print("Checking", model, device, flush=True)
        sim("bootstatus", device, "-b")
        log = out / (model + ".log")
        flags = [f"SWIFT_ACTIVE_COMPILATION_CONDITIONS=$(inherited) {condition}"] if condition else []
        with log.open("w") as stream:
            run = subprocess.run(["xcodebuild", "test", "-scheme", "SearchWeb", "-jobs", "2", *flags,
                                  "-destination", f"id={device}", "-derivedDataPath", "build",
                                  "-parallel-testing-enabled", "NO"], cwd=source, stdout=stream,
                                 stderr=subprocess.STDOUT, timeout=300)
        if traces:
            records = max(traces, key=lambda trace: trace["index"])["records"]
            (out / (model + "-events.json")).write_text(json.dumps(records, indent=2) + "\n")
        if run.returncode or not traces:
            raise SystemExit(f"Missing successful XCTest run or WebKit trace, see {log}")
        if inspect_device is not None:
            inspect_device(device)
        return records, log
    finally:
        try:
            sim("shutdown", device)
        finally:
            sim("delete", device)


def run_fixture(description, name, directory, archived_module, verify, *, check_log=None):
    """Replay a single HTML page with its companion XCTest or grade saved data."""
    saved = SOURCE.parents[1] / directory
    page = name.replace(" ", "")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("package", type=Path, nargs="?", help="extracted package or Web build directory")
    parser.add_argument("output", type=Path, nargs="?", help="new directory for simulator logs and results")
    parser.add_argument("--check-recorded", action="store_true", help="check the saved traces without Xcode")
    args = parser.parse_args()
    if args.check_recorded:
        if args.package or args.output:
            parser.error("Use --check-recorded alone")
        for model in MODELS:
            report = json.loads((saved / (model + ".json")).read_text())
            if report["module"] != archived_module:
                raise ValueError("Unexpected archived Web build")
            verify(report, model)
        return
    if not args.package or not args.output:
        parser.error("Expected package and output directories")
    out = args.output.resolve()
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        source = Path(tmp)
        pages = source / "pages"
        pages.mkdir()
        module = stage_module(args.package, pages / "current")
        shutil.copyfile(SOURCE / (page + ".html"), pages / "explore.html")
        with host(source, page + "Tests.swift") as traces:
            for model in MODELS:
                records, log = capture(model, source, out, traces, name=name)
                if check_log is not None:
                    check_log(model, log.read_text().splitlines())
                report = dict(model=model, runtime=RUNTIME, module=module, records=records)
                (out / (model + ".json")).write_text(json.dumps(report, indent=2)+"\n")
                verify(report, model)
