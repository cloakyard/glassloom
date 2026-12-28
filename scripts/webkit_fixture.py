"""Run a packaged Web fixture in an isolated WKWebView with simulator touch input."""
from contextlib import contextmanager
import functools
import http.server
import json
from pathlib import Path
import shutil
import subprocess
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
def host(source, fixture):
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
        swift = (SOURCE / "SearchWeb.swift").read_text().replace(":PORT/", f":{server.server_port}/")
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


def capture(model, source, out, traces, *, name, condition=None):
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
        return records, log
    finally:
        try:
            sim("shutdown", device)
        finally:
            sim("delete", device)
