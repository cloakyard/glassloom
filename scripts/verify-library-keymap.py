#!/usr/bin/env python3
"""Archive only the speech reports and lossless monitor audio from disposable desktops."""
import argparse
import base64
from html import escape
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


def recording(folder, run, step, title):
    keyboards = {"evdev-us": "Persistent keyboard", "wtype": "Temporary keyboards", "xdotool": "X11"}
    scale = run["scale"]
    parts = []
    state = run["states"][step]
    app = "GTK" if run["client"] == "gtk" else "Glassloom"
    action = "Button" if run["settings_action"] == "button" else "Ctrl-comma"
    label = f'{app} · {action} · {keyboards[run["keyboard"]]}'
    focus = state["focus"]
    focused = f'{focus["name"]} ({focus["role"]})' if focus else "unavailable"
    phrases = " ".join(state["phrases"])
    faults = run["failures"].get(step, [])
    verdict = "Missed" if faults else "Passed"
    clip = base64.b64encode((folder/f"{step}.flac").read_bytes()).decode("ascii")
    parts.append(f'<article><header><h3>{label}</h3><strong class="{verdict}">{verdict}</strong></header>'
                 f'<p>Focus on {escape(focused)} · {int(state["active_audio_ms"])} ms of active audio</p>'
                 f'<audio controls preload="none" aria-label="{title}, {label}, {scale}×" '
                 f'src="data:audio/flac;base64,{clip}"></audio>'
                 f'<p class="speech">{escape(phrases) or "No speech requested."}</p>')
    if faults:
        parts.append(f'<p class="Missed">{escape(", ".join(faults))}</p>')
    parts.append('</article>')
    return "\n".join(parts)


def write_report(root, path):
    """Generate readable transcripts and playable clips even without JavaScript."""
    actions = dict(settings="Open Settings", filter="Type p", opened="Open library",
                   list="Tab to Places", selected="Down to Pine", find="Find again")

    def order(item):
        key, spec = item
        return spec["backend"] == "x11", spec["client"] == "gtk", spec["settings_action"] == "button", key

    sections = []
    for scale in (1, 2):
        runs = {root/key: json.loads((root/key/"results.json").read_text())
                for key, spec in sorted(cases(), key=order) if spec["scale"] == scale}
        for step, title in actions.items():
            sections.append(f'<section data-scale="{scale}" data-step="{step}"><h2>{title} at {scale}×</h2>')
            for folder, run in runs.items():
                if step not in run["states"]:
                    continue  # The GTK control has no list.
                sections.append(recording(folder, run, step, title))
            sections.append('</section>')
    options = ''.join(f'<option value="{key}">{value}</option>' for key, value in actions.items())
    template = Path(__file__).with_name("library-keymap.html").read_text()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.replace("{{OPTIONS}}", options).replace("{{SECTIONS}}", "\n".join(sections)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--pack", type=Path, help="convert raw WAV captures and save the reports")
    parser.add_argument("--audio", action="store_true", help="recompute active audio from FLAC with ffmpeg")
    parser.add_argument("--report", type=Path, help="write an offline player with all transcripts and audio")
    args = parser.parse_args()
    summary = verify(args.root, args.pack, args.audio)
    path = (args.pack or args.root) / "summary.json"
    if args.pack:
        assert summary == verify(args.pack), "archiving changed measurements"
        path.write_text(json.dumps(summary, indent=2) + "\n")
    else:
        assert summary == json.loads(path.read_text()), "recorded results changed"
    if args.report:
        write_report(path.parent, args.report)
    for name, run in summary["runs"].items():
        print(name, "failed " + ", ".join(run["failures"]) if run["failures"] else "passed")
