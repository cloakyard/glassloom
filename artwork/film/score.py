"""Original 0.2 score for piano, bass, marimba, shaker and synthesized chimes."""

import subprocess
import wave
from functools import lru_cache
from pathlib import Path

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


def render(path, duration):
    mix = np.zeros((round(duration * RATE), 2))
    rng = np.random.default_rng(32)

    def play(name, start, semitones, level, gate, pan=0, release=0.24):
        if start >= duration:
            return
        take = sample(name)
        shift = 2 ** (semitones / 12)
        pos = round(start * RATE)
        frames = min(round((gate + release) * RATE), int((len(take) - 1) / shift), len(mix) - pos)
        phase = np.arange(frames) * shift
        indices = phase.astype(int)
        fraction = (phase - indices)[:, None]
        stereo = take[indices] * (1 - fraction) + take[indices + 1] * fraction
        t = np.arange(frames) / RATE
        envelope = np.minimum(1, t / 0.002) * np.clip((gate + release - t) / release, 0, 1) ** 2
        # A transposed sample may reach its recorded end before the key is released.
        envelope *= np.minimum(1, (frames - np.arange(frames)) / (0.015 * RATE))
        mix[pos : pos + frames] += stereo * (level * envelope[:, None]) * np.sqrt([1 - pan, 1 + pan])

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

    def chime(start, note, level, pan=0, duration=0.56):
        # Inharmonic upper partials give each change of state a glassy attack.
        pos = round(start * RATE)
        t = np.arange(min(round(duration * RATE), len(mix) - pos)) / RATE
        phase = 2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t
        tone = np.sin(phase) + (0.32 * np.sin(2.76 * phase) + 0.11 * np.sin(4.08 * phase)) * np.exp(-34 * t)
        tone *= level * np.exp(-6 * t / duration) * np.minimum(1, 900 * t)
        tone *= np.minimum(1, (duration - t) * 100)
        mix[pos : pos + len(t)] += tone[:, None] * np.sqrt([1 - pan, 1 + pan])

    # Two-second bars. Drop the pulse for the track change and comparison.
    progression = [
        (38, (54, 57, 61, 64)),
        (45, (52, 55, 59, 62)),
        (47, (54, 57, 61, 66)),
        (43, (54, 57, 59, 62)),
    ]
    for i in range(21):
        start = i * 2
        root, chord = progression[i % 4]
        for j, note in enumerate(chord):
            piano(start + 0.016 * j, note, 0.115 - j * 0.008, 2.65 if i == 20 else 1.36)
        play("bass-d1", start, root - 26, 0.26, 1.5 if i == 20 else 0.78, -0.12)
        if i == 20:
            break
        if i not in (0, 8, 15, 16):
            for j in range(8):
                at = start + j / 4 + (0.021 if j % 2 else 0) + rng.uniform(0, 0.006)
                play(
                    "shaker-2" if j % 2 else "shaker-1",
                    at,
                    rng.uniform(-0.5, 0.5),
                    (0.032 if j % 2 else 0.055) * rng.uniform(0.78, 1),
                    0.11,
                    0.27,
                )
            play("bass-d1", start + 1.26, root - 19, 0.12, 0.29, -0.1)
        for j, beat in enumerate((0.25, 0.75, 1.5)):
            if i in (0, 8, 15, 16) and j != 2:
                continue
            pitch = chord[(i + j) % 4] + 12
            play("marimba-c4", start + beat, pitch - 72, 0.10 if j == 0 else 0.067, 0.38, 0.26 * (j - 1))
        if i % 2 == 0:
            piano(start + 1.0, chord[2] + 12, 0.16, 0.61)
    # A soft pitched kick joins the plucked bass as the player opens.
    t = np.arange(round(RATE * 0.36)) / RATE
    kick = np.sin(2 * np.pi * (54 * t + 2.2 * (1 - np.exp(-t * 42)))) * np.exp(-14 * t) * np.minimum(1, 600 * t)
    kick *= np.minimum(1, (0.36 - t) * 110)
    for beat in range(4, 40):
        if beat not in (16, 17, 30, 31, 32, 33):
            start = beat * RATE
            mix[start : start + len(t)] += kick[:, None] * (0.135 if beat % 2 == 0 else 0.083)
    for j, note in enumerate((69, 71, 73, 76, 81)):
        chime(9.50 + j * 0.5, note, 0.072, -0.5 + j * 0.25)
    for at, note in (
        (1.42, 76),
        (2, 81),
        (4, 78),
        (8, 76),
        (13, 78),
        (16.88, 73),
        (18, 81),
        (22, 71),
        (23, 74),
        (24.75, 78),
        (26, 76),
        (30, 71),
        (32, 73),
        (34, 76),
        (38, 78),
        (40, 81),
    ):
        chime(at, note, 0.12, duration=1.25 if at == 40 else 0.59)
    for delay, gain in ((0.043, 0.08), (0.072, 0.045), (0.137, 0.025)):
        offset = round(delay * RATE)
        mix[offset:] += gain * mix[:-offset, ::-1].copy()
    mix[-RATE:] *= np.linspace(1, 0, RATE)[:, None] ** 1.5
    mix *= 0.78 / np.max(np.abs(mix))
    with wave.open(str(path), "wb") as output:
        output.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(np.rint(mix * 32767).astype("<i2").tobytes())
