#!/usr/bin/env python3
"""Archive only the speech reports and lossless monitor audio from disposable desktops."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import wave

ROOT = Path(__file__).resolve().parents[1]
speech = runpy.run_path(str(ROOT / "ports/linux/library_speech.py"))
ARCHIVE = ROOT / "evidence/interaction/library-speech/keymap"


def cases():
    for scale in (1, 2):
        for mode in ("fixed", "wtype", "x11"):
            backend = "x11" if mode == "x11" else "wayland"
            for action in (("shortcut",) if mode == "x11" else ("shortcut", "button", "gtk")):
                yield f"{mode}-{action}/{backend}-{scale}", dict(
                    backend=backend, scale=scale, appearance="light",
                    keyboard={"fixed": "evdev-us", "wtype": "wtype", "x11": "xdotool"}[mode],
                    reader_display="x11" if backend == "x11" else "xwayland",
                    client="gtk" if action == "gtk" else "glassloom",
                    settings_action="button" if action == "button" else "shortcut")


def monitor(path, dest=None):
    if dest:
        with wave.open(str(path.with_suffix(".wav")), "rb") as wav:
            assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, speech["RATE"])
            original = wav.readframes(wav.getnframes())
        output = dest / path.name
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i",
                        path.with_suffix(".wav"), "-map_metadata", "-1", "-compression_level", "8",
                        output], check=True)
        path = output
    pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path,
                                   "-f", "s16le", "-"])
    if dest:
        assert original == pcm, f"{path}: changed samples"
    return speech["active_audio_ms"](pcm)


def verify(root, pack=None, audio=False):
    """Preserve failed steps. A reproducible failure is still a failed checkpoint."""
    runs = {}
    for key, expected in cases():
        folder = root / key
        report = json.loads((folder / "results.json").read_text())
        assert all(report[k] == v for k, v in expected.items()), f"{key}: wrong fixture"
        assert report["source"].endswith(".monitor"), key
        if not runs:
            packages = report["packages"]
        assert report["packages"] == packages, f"{key}: mixed versions"
        names = [step[0] for step in speech["checkpoints"](expected["client"])]
        assert set(report["states"]) == set(report["reader_keys"]) == set(names), key
        failed = speech["failures"](report)
        assert failed == report["failures"], f"{key}: speech verdict changed"
        dest = pack / key if pack else None
        if dest:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / "results.json", dest / "results.json")
        for step in names:
            path = folder / f"{step}.flac"
            if audio or dest:
                assert monitor(path, dest) == report["states"][step]["active_audio_ms"], (key, step)
            else:
                assert path.is_file() and path.stat().st_size > 0, path
        runs[key] = dict(reader_keys_after_filter=report["reader_keys"]["filter"],
                         insertion=report["insertion"], filter=report["states"]["filter"],
                         settings=report["states"]["settings"],
                         interrupted=report["interrupted"], failures=failed)
    return dict(packages=packages, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--pack", type=Path, help="convert raw WAV captures and save the reports")
    parser.add_argument("--audio", action="store_true", help="recompute active audio from FLAC with ffmpeg")
    args = parser.parse_args()
    summary = verify(args.root, args.pack, args.audio)
    path = (args.pack or args.root) / "summary.json"
    if args.pack:
        assert summary == verify(args.pack), "archiving changed measurements"
        path.write_text(json.dumps(summary, indent=2) + "\n")
    else:
        assert summary == json.loads(path.read_text()), "recorded results changed"
    for name, run in summary["runs"].items():
        print(name, "failed " + ", ".join(run["failures"]) if run["failures"] else "passed")
