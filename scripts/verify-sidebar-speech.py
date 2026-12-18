"""Check AT-SPI focus, scrolling, speech requests and captured Orca audio independently."""
import argparse
import json
from pathlib import Path
import runpy

LIBRARY = runpy.run_path(str(Path(__file__).with_name("verify-library-keymap.py")))
SPEECH = LIBRARY["speech"]
ROOT = LIBRARY["ROOT"] / "evidence/interaction/sidebar/speech"
# In the six-line viewport Archive first appears after Down from Recent.
# The last item in the collapsed Projects branch includes the trailing inset.
Y = dict(inbox=32, shared=32, removed=32, saved=64, local=128, recent=160,
         archive=160, projects=150, design=160, icons=160, parent=128)


def opening(log):
    """Only keep the ordering of four events in our disposable fixture."""
    events = []
    for line in log.read_text(errors="replace").splitlines():
        line = line.replace("[frame: 'Glass sidebar']", "[frame]")
        if "EVENT MANAGER: object:selection-changed for [tree] in sidebar (AccessKit) (0, 0, 0)" in line:
            key = "selection"
        elif "EVENT MANAGER: object:state-changed:focused for [frame] in sidebar (AccessKit) (1, 0, 0)" in line:
            key = "frame focus"
        elif "SPEECH OUTPUT: 'Inbox." in line:
            key = "Inbox requested"
        elif "EVENT MANAGER: object:state-changed:focused for [tree item: 'Inbox'] in sidebar (AccessKit) (1, 0, 0)" in line:
            events.append("Inbox focus")
            break
        else:
            continue
        if key not in events:
            events.append(key)
    return events


def inspect(report):
    backend, scale = report["backend"], report["scale"]
    assert backend in ("x11", "wayland") and scale in (1, 2)
    assert report["client"] == "sidebar" and report["source"].endswith(".monitor")
    assert report["keyboard"] == ("evdev-us" if backend == "wayland" else "xdotool")
    assert report["reader_display"] == ("xwayland" if backend == "wayland" else "x11")
    assert report["interrupted"] is None and report["appearance"] == "light"
    assert report["before_tab"] == {"role": "frame", "name": "Glass sidebar"}, "premature row focus"
    assert list(report["states"]) == list(Y)
    issues = SPEECH["failures"](report)
    assert issues == report["failures"], "unexpected speech verdict"
    for step, _, (name,) in SPEECH["SIDEBAR_STEPS"]:
        state = report["states"][step]
        assert state["focus"] == dict(name=name, role="tree item"), (step, "focus")
        rows = report["rows"][step]
        selected = [r for r in rows if r["selected"]]
        assert [r["name"] for r in selected] == [name], (step, "selection")
        row = selected[0]
        assert row["y"] == scale * Y[step] and row["height"] == scale * 32, (step, "position", row)

    def names(step):
        return [r["name"] for r in report["rows"][step]]

    assert report["opening"][-1] == "Inbox focus" and "frame focus" in report["opening"]
    assert "Shared" not in names("removed") and "Shared" in names("shared")
    assert "Archive" not in names("recent") and "Archive" in names("archive")
    return dict(focused=len(Y), spoken=len(Y)-len(issues), missed=issues, opening=report["opening"])


def grade(folder, dest=None, audio=False):
    report = json.loads((folder / "results.json").read_text())
    if dest:
        report["opening"] = opening(folder / "orca.log")
    summary = inspect(report)
    if dest:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    for step, state in report["states"].items():
        clip = folder / f"{step}.flac"
        if dest or audio:
            assert LIBRARY["monitor"](clip, dest) == state["active_audio_ms"], (step, "audio")
        else:
            assert clip.read_bytes().startswith(b"fLaC"), clip
    return summary


def verify(root, pack=None, audio=False):
    result = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            folder = root / name
            report = json.loads((folder / "results.json").read_text())
            assert (report["backend"], report["scale"]) == (backend, scale), name
            result[name] = grade(folder, pack / name if pack else None, audio)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--pack", type=Path, help="Write sanitized results and lossless recordings here")
    parser.add_argument("--audio", action="store_true", help="Decode and measure each FLAC with ffmpeg")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = verify(args.root, args.pack, args.audio)
    path = (args.pack or args.root) / "summary.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print(result)
