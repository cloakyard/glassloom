"""Original 0.2 score for piano, bass, marimba, shaker and synthesized chimes."""

from functools import lru_cache
from pathlib import Path
import subprocess
import wave

import numpy as np

RATE = 48000
SAMPLES = Path(__file__).resolve().parent / "samples"


@lru_cache(None)
def sample(name):
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(SAMPLES / (name + ".flac")),
            "-ac",
            "2",
            "-ar",
            str(RATE),
            "-f",
            "f32le",
            "-",
        ]
    )
    take = np.frombuffer(raw, dtype="<f4").reshape(-1, 2).copy()
    take -= take.mean(axis=0)
    return take / np.max(np.abs(take))


def render(path, duration, actions):
    mix = np.zeros((round(duration * RATE), 2))
    rng = np.random.default_rng(32)

    def play(name, start, semitones, level, gate, pan=0, release=0.24):
        if start >= duration:
            return
        take = sample(name)
        shift = 2 ** (semitones / 12)
        pos = round(start * RATE)
        frames = min(
            round((gate + release) * RATE), int((len(take) - 1) / shift), len(mix) - pos
        )
        phase = np.arange(frames) * shift
        indices = phase.astype(int)
        fraction = (phase - indices)[:, None]
        stereo = take[indices] * (1 - fraction) + take[indices + 1] * fraction
        t = np.arange(frames) / RATE
        envelope = (
            np.minimum(1, t / 0.002)
            * np.clip((gate + release - t) / release, 0, 1) ** 2
        )
        # A transposed sample may reach its recorded end before the key is released.
        envelope *= np.minimum(1, (frames - np.arange(frames)) / (0.015 * RATE))
        mix[pos : pos + frames] += (
            stereo * (level * envelope[:, None]) * np.sqrt([1 - pan, 1 + pan])
        )

    def piano(time, note, level, hold):
        root = min((53, 65, 77), key=lambda pitch: abs(pitch - note))
        play(
            {53: "piano-f3", 65: "piano-f4", 77: "piano-f5"}[root],
            time,
            note - root,
            level,
            hold,
            (note - 64) / 85,
            release=0.42,
        )

    def chime(start, note, level, pan=0, duration=.56):
        # Inharmonic upper partials give each change of state a glassy attack.
        pos = round(start * RATE)
        t = np.arange(min(round(duration * RATE), len(mix) - pos)) / RATE
        phase = 2 * np.pi * 440 * 2**((note - 69) / 12) * t
        tone = np.sin(phase) + (.32 * np.sin(2.76 * phase) + .11 * np.sin(4.08 * phase)) * np.exp(-34*t)
        tone *= level * np.exp(-6*t/duration) * np.minimum(1, 900*t)
        tone *= np.minimum(1, (duration - t) * 100)
        mix[pos:pos+len(t)] += tone[:, None] * np.sqrt([1-pan, 1+pan])

    # Two-second bars. Each four-second cut lands on the downbeat.
    progression = [(38, (54, 57, 61, 64)), (45, (52, 55, 59, 62)),
                   (47, (54, 57, 61, 66)), (43, (54, 57, 59, 62))]
    for i in range(21):
        start = i * 2
        root, chord = progression[i % 4]
        for j, note in enumerate(chord):
            piano(start + .016 * j, note, .115 - j * .008, 2.65 if i == 20 else 1.36)
        play("bass-d1", start, root - 26, .26, 1.5 if i == 20 else .78, -.12)
        if i == 20:
            break
        if i not in (6, 7, 8, 9):
            for j in range(8):
                at = start + j / 4 + (.021 if j % 2 else 0) + rng.uniform(0, .006)
                play("shaker-2" if j % 2 else "shaker-1", at, rng.uniform(-.5, .5),
                     (.032 if j % 2 else .055) * rng.uniform(.78, 1), .11, .27)
            play("bass-d1", start + 1.26, root - 19, .12, .29, -.1)
        for j, beat in enumerate((.25, .75, 1.5)):
            if i in (6, 7, 8, 9) and j != 2:
                continue
            pitch = chord[(i + j) % 4] + 12
            play("marimba-c4", start + beat, pitch - 72, .10 if j == 0 else .067, .38, .26 * (j - 1))
        if i % 2 == 0:
            piano(start + 1.0, chord[2] + 12, .16, .61)
    for key, note in (("next", 74), ("zoom", 69), ("keep", 78)):
        chime(actions[key], note, .13, .26)
    for j, note in enumerate((71, 73, 76)):
        chime(actions["zoom"] + (j + 1) * .56, note, .061, -.4 + j * .4)
    for at, note in ((1.42, 76), (2.08, 81), (12.38, 78), (13.88, 73), (15, 74), (17.5, 69),
                     (20, 69), (21.65, 73), (23.55, 76), (26.6, 78), (32, 76), (36, 71), (40, 81)):
        chime(at, note, .12, duration=1.25 if at == 40 else .59)
    for delay, gain in ((0.043, 0.08), (0.072, 0.045), (0.137, 0.025)):
        offset = round(delay * RATE)
        mix[offset:] += gain * mix[:-offset, ::-1].copy()
    mix[-RATE:] *= np.linspace(1, 0, RATE)[:, None] ** 1.5
    mix *= 0.78 / np.max(np.abs(mix))
    with wave.open(str(path), "wb") as output:
        output.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(np.rint(mix * 32767).astype("<i2").tobytes())
