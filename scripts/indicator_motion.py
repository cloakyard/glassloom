"""Lossless Mac control crops, time-based cycle estimates and paired replay clips."""
import subprocess

import numpy as np
from PIL import Image


def sampling_issue(times):
    """Check the recorder's timestamps independently of the animation pixels."""
    times = np.asarray(times)
    if times.ndim != 1 or not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
        return "Sample times must be finite and strictly increasing"
    if len(times) < 60:
        return f"Only {len(times)} samples, need at least 60"
    if times[-1] - times[0] < 3250:
        return f"Only {times[-1]-times[0]:.2f} ms recorded, need at least 3250 ms"
    gaps = np.diff(times)
    index = int(gaps.argmax())
    if gaps[index] >= 160:
        return f"{gaps[index]:.2f} ms sample gap at {times[index]:.2f} ms, need less than 160 ms"
    return None


def crops(folder, count):
    archive = folder/"motion.npz"
    raw = folder/"frames.bgra"
    if raw.exists():
        frames = np.memmap(raw, dtype="u1", mode="r").reshape(count, 180, 480, 4)[:, :, :, 2::-1]
        np.savez_compressed(archive, bar=frames[:, 12:28], wheel=frames[:, 108:172, 208:272])
    with np.load(archive, allow_pickle=False) as saved:
        bar, wheel = saved["bar"], saved["wheel"]
    assert bar.shape == (count, 16, 480, 3) and wheel.shape == (count, 64, 64, 3)
    return bar, wheel


def period(times, values, low, high):
    # Use presentation time, rather than assuming a fixed refresh rate.
    grid = np.arange(times[0], times[-1], 5)
    samples = np.stack([np.interp(grid, times, channel) for channel in values.T], axis=1)
    return min(range(low//5, high//5+1), key=lambda n: abs(samples[n:]-samples[:-n]).mean())*5


def movie(root, theme, tracks, duration=3500, poster=10):
    # Match by elapsed time from the command. Hold each sample until its successor.
    frames = []
    for t in np.arange(0, duration, 1000/30):
        image = np.empty((256, 512, 3), dtype="u1")
        for y, (times, bar, wheel) in zip((0, 128), tracks):
            i = np.searchsorted(times, t, side="right")-1
            assert 0 <= i < len(times)
            image[y:y+128] = wheel[i, 0, 0]
            image[y+16:y+32, 16:496] = bar[i]
            image[y+48:y+112, 224:288] = wheel[i]
        frames.append(image)
    Image.fromarray(frames[poster]).save(root/f"{theme}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "-s", "512x256", "-r", "30", "-i", "-", "-an", "-vcodec", "libx264",
                    "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", root/f"{theme}.mp4"],
                   input=np.stack(frames).tobytes(), check=True)
