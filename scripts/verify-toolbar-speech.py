"""Check the full multilingual menu requests, actual focus, audio and reader shutdown."""
import argparse
import json
from pathlib import Path
import runpy

LIBRARY = runpy.run_path(str(Path(__file__).with_name("verify-library-keymap.py")))
SPEECH = LIBRARY["speech"]
ROOT = LIBRARY["ROOT"] / "evidence/interaction/adaptive-toolbar/bidi/speech"


def grade(folder, backend, scale, dest=None, audio=False, client="toolbar"):
    report = json.loads((folder / "results.json").read_text())
    assert report["client"] == client and report["appearance"] == "light", folder
    assert report["backend"] == backend and report["scale"] == scale, folder
    assert report["keyboard"] == ("xdotool" if backend == "x11" else "evdev-us")
    assert report["reader_display"] == ("x11" if backend == "x11" else "xwayland")
    assert report["source"].endswith(".monitor") and report["interrupted"] is None, folder
    assert report["reader_exit"] in (0, 15) and report["shutdown_complete"], folder
    assert SPEECH["failures"](report) == report["failures"] == {}, folder
    steps = SPEECH["checkpoints"](client)
    assert list(report["states"]) == [step for step, _, _ in steps]
    if dest:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    for step, _, captions in steps:
        state = report["states"][step]
        # Every command in a joined parent row must occur together, in order.
        # Finding the individual words in unrelated announcements is insufficient.
        if client == "toolbar":
            expected = " / ".join(captions)
            assert any(expected in phrase for phrase in state["phrases"]), (folder, step)
        elif step in ("water", "all", "filter-water"):
            assert any(f"{captions[0]} selected radio button" in phrase for phrase in state["phrases"]), step
        elif step == "submit":
            assert any("Find places entry Lake" in phrase for phrase in state["phrases"]), step
        clip = folder / f"{step}.flac"
        if dest or audio:
            assert LIBRARY["monitor"](clip, dest) == state["active_audio_ms"], clip
        else:
            assert clip.read_bytes().startswith(b"fLaC"), clip
    return len(steps)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?")
    parser.add_argument("--search", action="store_true", help="Check scoped search on both Linux backends")
    parser.add_argument("--pack", type=Path, help="Save reports and lossless monitor recordings")
    parser.add_argument("--audio", action="store_true", help="Recheck decoded samples with ffmpeg")
    args = parser.parse_args()
    root = args.root or (ROOT.parents[1] / "search/speech" if args.search else ROOT)
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            count = grade(root / name, backend, scale, args.pack / name if args.pack else None,
                          args.audio, "search" if args.search else "toolbar")
            print(name, count, "focused controls with matching Orca requests, audio and clean shutdown")


if __name__ == "__main__":
    main()
