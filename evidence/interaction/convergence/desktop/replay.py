"""Replay the same delivered inputs as mouse and contact events in the tab model."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]
CHECK = runpy.run_path(str(ROOT / "scripts/check-tab-releases"))
TABS = CHECK["TABS"]


def recorder(folder):
    # Build a private test target so published crates need no fixture files.
    for name in ("Cargo.lock", "Cargo.toml", "build.rs"):
        shutil.copyfile(ROOT / name, folder / name)
    for name in ("src", "crates/glassloom"):
        shutil.copytree(ROOT / name, folder / name)
    (folder / ".deps").symlink_to(ROOT / ".deps", target_is_directory=True)
    lens = folder / "crates/glassloom/src/navigation/lens.rs"
    # Reuse the native contact reader. Compare identical in-slot hits and
    # positions, including the final mouse packet, on both routing paths.
    harness = (TABS / "trajectory/gpui/replay.rs").read_text()
    edits = [
        ("motion.begin(i, p, true, at(values[0]));", """
                let mouse = std::env::var_os("TEST_MOUSE").is_some();
                motion.motion = match std::env::var("TEST_PROFILE").unwrap().as_str() {
                    "automatic" => GlassTabMotion::Automatic,
                    "touch" => GlassTabMotion::Touch,
                    _ => panic!("unknown motion"),
                };
                motion.begin(i, p, !mouse, at(values[0]));
                assert_ne!(motion.grip.unwrap().touch_input, mouse);"""),
        ("let j = motion.finish(Some(point(v(1), v(2))), t).unwrap();", """
                let end = point(v(1), v(2));
                let j = if motion.grip.unwrap().touch_input {
                    motion.finish(Some(end), t).unwrap()
                } else {
                    motion.finish_input(Some(end), motion.target(end), t).unwrap().0
                };"""),
        ("let b = f.optical_bounds(style);", """
                let b = f.optical_bounds(if f.pointer { GlassTabLens::pointer(f.rect) } else { style });"""),
    ]
    for old, new in edits:
        if harness.count(old) != 1:
            raise ValueError("Review the archived recorder before adapting it")
        harness = harness.replace(old, new)
    with lens.open("a") as f:
        f.write("\n" + harness)
    command = ["cargo", "test", "--no-run", "--locked", "-p", "glassloom", "--lib", "--message-format=json"]
    output = subprocess.check_output(command, cwd=folder, text=True)
    binaries = [row["executable"] for row in map(json.loads, output.splitlines())
                if row.get("executable") and row["target"]["name"] == "glassloom"]
    binary, = binaries
    return binary


def read(binary, contacts, profile, mouse):
    env = dict(os.environ, TEST_PROFILE=profile, CONTACTS=str(contacts))
    if mouse:
        env["TEST_MOUSE"] = "1"
    else:
        env.pop("TEST_MOUSE", None)
    output = subprocess.check_output([binary, "navigation::lens::recorded", "--exact", "--nocapture"], env=env)
    return [line for line in output.splitlines() if line.startswith(b"REPLAY ")]


def measure(binary):
    report = {}
    for study in (*CHECK["STUDIES"], "turns"):
        path = TABS / study / "gpui/contacts.txt"
        rows = path.read_text().splitlines()
        samples = sum(line.startswith("check ") for line in rows)
        direct = read(binary, path, "automatic", False)
        opted = read(binary, path, "touch", True)
        if not samples or len(direct) != samples or direct != opted:
            raise ValueError(f"{study} diverged between the contact and mouse replay")
        report[study] = dict(gestures=sum(line.startswith("down ") for line in rows), samples=samples,
                             bounds_sha256=sha256(b"\n".join(opted)+b"\n").hexdigest())
        if study == "turns":
            for key, profile in (("automaticMouse", "automatic"), ("touchMouse", "touch")):
                report[study][key] = CHECK["score_turns"](path, read(binary, path, profile, True))
    return report


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(measure(recorder(Path(tmp))), indent=2))
