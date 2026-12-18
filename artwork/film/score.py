"""Original Fieldwork score for upright piano, plucked bass, marimba and shaker."""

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

    # The opening motif leaves room before each answer. The bass changes under
    # the same upper notes as the second photograph and its magnification arrive.
    bars = [
        (0.12, 38, (54, 57, 61, 64)),
        (2.79, 47, (54, 57, 61, 66)),
        (5.45, 43, (54, 57, 59, 62)),
        (8.12, 45, (52, 57, 59, 62)),
        (10.79, 38, (54, 57, 61, 66)),
        (13.45, 42, (52, 57, 61, 64)),
        (16.12, 43, (54, 57, 59, 62)),
        (18.79, 45, (52, 55, 59, 62)),
        (21.45, 38, (50, 54, 59, 64)),
        (24.12, 47, (54, 57, 61, 66)),
        (26.79, 43, (54, 57, 59, 62)),
        (29.45, 40, (52, 55, 59, 66)),
        (32.12, 45, (52, 55, 59, 62)),
        (34.79, 42, (52, 57, 61, 64)),
        (37.45, 43, (54, 57, 59, 62)),
        (40.12, 38, (50, 54, 59, 64, 69)),
    ]
    for i, (time, root, chord) in enumerate(bars):
        for j, note in enumerate(chord):
            piano(
                time + (0.033 if i == len(bars) - 1 else 0.023) * j,
                note,
                0.125 - 0.009 * j,
                2.6 if i == len(bars) - 1 else 1.5,
            )
        if i:
            play("bass-d1", time + 0.024, root - 26, 0.23, 1.30, -0.12)
        if i in (2, 3, 5, 6):
            play("bass-d1", time + 1.70, root + 7 - 26, 0.10, 0.35, -0.10)
        if 1 <= i <= 6 or 9 <= i <= 13:
            for j in range(8):
                at = time + j / 3 + (0.028 if j % 2 else 0) + rng.uniform(-0.009, 0.009)
                play(
                    "shaker-2" if j % 2 else "shaker-1",
                    at,
                    rng.uniform(-0.6, 0.6),
                    (0.034 if j % 2 else 0.055) * rng.uniform(0.72, 1),
                    0.13,
                    0.27,
                )
    for time, note, level, hold in (
        (0.56, 73, 0.22, 0.48),
        (1.29, 69, 0.18, 0.65),
        (2.26, 66, 0.19, 0.32),
        (3.47, 71, 0.18, 0.43),
        (4.14, 73, 0.15, 0.33),
        (4.82, 76, 0.18, 0.40),
        (6.46, 74, 0.19, 0.59),
        (8.83, 71, 0.17, 0.56),
        (9.51, 69, 0.14, 0.42),
        (11.48, 73, 0.20, 0.96),
        (12.88, 69, 0.15, 0.30),
        (14.13, 66, 0.17, 0.58),
        (15.48, 69, 0.16, 0.37),
        (16.84, 71, 0.20, 0.70),
        (18.09, 74, 0.15, 0.50),
        (19.45, 73, 0.15, 0.48),
        (20.18, 71, 0.13, 0.48),
        (21.50, 66, 0.20, 1.42),
        (22.02, 69, 0.14, 1.28),
        (24.44, 73, 0.17, 0.54),
        (25.15, 76, 0.14, 0.54),
        (26.12, 78, 0.15, 0.42),
        (27.14, 74, 0.18, 0.52),
        (28.48, 71, 0.14, 0.67),
        (29.48, 66, 0.20, 0.86),
        (30.81, 69, 0.15, 0.38),
        (31.50, 71, 0.14, 0.37),
        (32.18, 74, 0.19, 1.24),
        (34.86, 73, 0.18, 0.62),
        (35.56, 69, 0.15, 0.54),
        (36.52, 66, 0.16, 0.53),
        (37.56, 71, 0.18, 0.86),
        (38.83, 69, 0.14, 0.67),
        (40.24, 66, 0.18, 1.63),
        (40.89, 73, 0.12, 1.62),
    ):
        piano(time, note, level, hold)
    # Short acoustic cues track the measured gestures. Give the held slider
    # one rising answer, leaving the space after the pick for the piano cadence.
    for key, note in (("next", 74), ("zoom", 69), ("keep", 78)):
        play("marimba-c4", actions[key], note - 72, 0.14, 0.48, -0.20)
    for dt, note in ((0.55, 71), (1.28, 73), (1.92, 76)):
        play("marimba-c4", actions["zoom"] + dt, note - 72, 0.07, 0.50, 0.15)
    for delay, gain in ((0.043, 0.08), (0.072, 0.045), (0.137, 0.025)):
        offset = round(delay * RATE)
        mix[offset:] += gain * mix[:-offset, ::-1].copy()
    mix[-RATE:] *= np.linspace(1, 0, RATE)[:, None] ** 1.5
    mix *= 0.78 / np.max(np.abs(mix))
    with wave.open(str(path), "wb") as output:
        output.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(np.rint(mix * 32767).astype("<i2").tobytes())
