"""Build each hidden Metal study in one shared workspace, then run independently."""
import fcntl
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def capture(out, example, inputs, *, scene=None, extra=(), launch=None, observe=None, outline=False):
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    out.mkdir(parents=True)
    name = example + "_replay"
    folder = "crates/glassloom/examples/"
    scene_path = folder + (scene or example) + "/scene.rs"
    # A scene can include sibling Rust modules or embedded fixtures. Only
    # copy named examples and normalize shared files like ../quill/note.txt.
    sources = {}
    for filename in extra:
        path = ((ROOT / scene_path).parent / filename).resolve()
        sources[folder + path.relative_to(ROOT / folder).as_posix()] = path
    with tempfile.TemporaryDirectory() as tmp:
        with (cache / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            _, files = inspector["sources"]({
                folder + name + ".rs": native / (example.title() + "Replay.rs"),
                folder + "control_replay.rs": native / "ControlReplay.rs",
                scene_path: ROOT / scene_path,
                **sources,
            })
            for source in ("EdgeAppearance.m", "ControlPeers.m"):
                files["crates/glassloom/src/button_access.m"] += b"\n" + (native / source).read_bytes()
            if outline:
                files["crates/glassloom/src/outline_access.m"] += b"\n" + (native / "TablePeers.m").read_bytes()
            inspector["prepare"](files, sys.stderr)
            command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom",
                       "--example", name, "--message-format=json-render-diagnostics"]
            messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
            executable, = [m["executable"] for m in map(json.loads, messages)
                           if m.get("executable") and m["target"]["name"] == name]
            # A concurrent build may replace its binary once the lock is released.
            binary = shutil.copy2(executable, tmp)
        (out / "host.txt").write_bytes(subprocess.check_output(["sw_vers"]) +
                                      subprocess.check_output(["xcodebuild", "-version"]))
        for theme in ("light", "dark"):
            dest = out / theme
            dest.mkdir()
            args, env = launch(dest) if launch else ([], None)
            data = subprocess.check_output([binary, theme, inputs, *args], cwd=dest, timeout=100, env=env)
            lines = data.decode().splitlines()
            frames = json.loads(lines[-1])
            if observe:
                observe(lines, frames)
            records = ",\n".join("  " + json.dumps(row, ensure_ascii=False) for row in frames)
            (dest / "states.json").write_text("[\n" + records + "\n]\n")
