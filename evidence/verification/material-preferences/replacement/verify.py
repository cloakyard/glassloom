"""Recheck interrupted material replacements without a browser."""
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PATHS = [
    ("chromium", "Opaque", 16), ("firefox", "Opaque", 8), ("webkit", "Opaque", 8),
] + [("chromium", "WebGPU", 16), ("chromium", "WebGL 2", 16)] * 2
STALE = [
    "stale dark normal 222/67/95 228/69/101 234/71/104 240/72/108 246/74/112",
    "stale dark more 32/232/156 38/233/162 44/233/168 50/234/174 56/235/180",
    "stale light more 0/255/178 10/255/181 20/255/184 30/255/187 40/255/190",
    "stale light normal 210/0/51 220/0/54 230/0/56 240/0/58 250/0/61",
]


def verify(name, version, status, faces):
    lines = (HERE / f"{name}.txt").read_text().splitlines()
    assert [s for s in lines if s.startswith("glassloom-")] == [version, version]
    assert any("vendor: 'apple'" in s and "isFallbackAdapter: false" in s for s in lines)
    assert any("ANGLE Metal Renderer: Apple M" in s for s in lines)
    assert any("SwiftShader" in s for s in lines)
    expected = []
    for engine, backend, count in PATHS:
        if name == "before":
            expected.extend(STALE * (count // 8))
        expected.append(f"{engine} {backend} {count} material replacements {status} during pointer capture")
    assert [s for s in lines if s.startswith("stale ") or "material replacements" in s] == expected
    with Image.open(HERE / f"{name}.png") as image:
        assert image.size == (360, 96)
        for i, face in enumerate(faces):
            assert image.getpixel((7 + 72*i, 24))[:3] == (face,) * 3


if __name__ == "__main__":
    verify("before", "glassloom-f2e7a9edc014537e", "reproduced", [222, 228, 234, 240, 246])
    verify("after", "glassloom-fa4914b36b85a3f3", "passed", [32, 38, 44, 50, 56])
    print("96 Web panel replacements across seven paths and 10 saved face samples checked")
