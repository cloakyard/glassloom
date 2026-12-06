"""Lossless storage for the 2× sheet replay crop."""
import hashlib
import json
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def frames(path, info, pack):
    """Deduplicate identical frames, retaining every original presentation timestamp."""
    raw = path/"frames.bgra"
    if raw.exists():
        data = np.memmap(raw, np.uint8, "r").reshape(-1, 560, 640, 4)
        unique = {}
        ids = [unique.setdefault(hashlib.sha256(im).digest(), len(unique)) for im in data]
        rgb = data[np.unique(ids, return_index=True)[1], :, :, 2::-1]
        if pack:
            pack.mkdir(parents=True, exist_ok=True)
            for k in range(0, len(rgb), 80):
                group = rgb[k:k+80]
                tiles = np.zeros(((len(group)+7)//8*8, 560, 640, 3), np.uint8)
                tiles[:len(group)] = group
                sheet = tiles.reshape(-1, 8, 560, 640, 3).transpose(0, 2, 1, 3, 4)
                Image.fromarray(sheet.reshape(-1, 5120, 3)).save(
                    pack/f"frames-{k//80}.webp", lossless=True, method=2)
            (pack/"timeline.json").write_text(json.dumps(dict(info, frame_index=ids), indent=2)+"\n")
    else:
        ids = info["frame_index"]
        rgb = np.empty((max(ids)+1, 560, 640, 3), np.uint8)
        for k in range(0, len(rgb), 80):
            with Image.open(path/f"frames-{k//80}.webp") as image:
                sheet = np.asarray(image).reshape(-1, 560, 8, 640, 3)
                tiles = sheet.transpose(0, 2, 1, 3, 4).reshape(-1, 560, 640, 3)
                rgb[k:k+80] = tiles[:len(rgb)-k]
    assert len(ids) == len(info["frames_ms"]) and min(ids) == 0
    return np.array(ids), rgb


def video(path, pairs, scenes, poster, frame_count=42):
    """Show the original captures at half speed, aligned to each keyboard event."""
    command = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "664x720", "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-crf", "15",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    title = ImageFont.load_default(size=23)
    caption = ImageFont.load_default(size=20)
    with subprocess.Popen(command, stdin=subprocess.PIPE) as writer:
        for name, label in scenes:
            for i in range(frame_count):
                board = Image.new("RGB", (664, 720), "#faf9f6")
                pen = ImageDraw.Draw(board)
                pen.text((332, 20), label, anchor="mm", font=title, fill="#202321")
                for row, pair in enumerate(pairs):
                    top = 105 + 320*row
                    for col, run in enumerate(pair):
                        x = 8+328*col
                        if not row:
                            pen.text((x+160, 55), ("SwiftUI", "GPUI")[col], anchor="mm", font=title, fill="#202321")
                        index = run.index(name, i*1000/60-100)
                        image = Image.fromarray(run.pixels[index])
                        board.paste(image.resize((320, 280), Image.Resampling.LANCZOS), (x, top))
                    pen.text((332, top-17), ("Standard motion", "Reduce Motion")[row], anchor="mm",
                             font=caption, fill="#202321")
                if (name, i) == poster:
                    board.save(path.with_suffix(".png"))
                writer.stdin.write(board.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0
