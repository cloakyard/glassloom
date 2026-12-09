"""Compare direct window hashes and SwiftUI scores with the bounded-copy baseline."""
import json
from pathlib import Path

evidence = Path(__file__).resolve().parents[1]/"evidence"
count = 0
for theme in ("light", "dark"):
    root = evidence/"performance/direct"/theme
    # Both snapshots belong to the same material revision. The current preview
    # also includes later optical changes that legitimately alter these pixels.
    expected = json.loads((root/"bounded-windows.json").read_text())["runs"]
    actual = json.loads((root/"windows.json").read_text())["runs"]
    assert actual.keys() == expected.keys()
    for name, run in actual.items():
        scale = expected[name]["device_scale"]
        expected_targets = [f"glass-target {w*scale}x{h*scale} direct=true"
                            for w, h in [(700, 364), (804, 404), (700, 364)]]
        assert run["targets"][-3:] == expected_targets
        assert all(t.endswith(" direct=true") for t in run["targets"])
        hashes = expected[name]["rgb_sha256"]
        assert run["rgb_sha256"] == hashes, (theme, name)
        assert run["swiftui"] == expected[name]["swiftui"], (theme, name)
        count += len(hashes)
assert count == 200
print(f"Matched {count} Linux window captures and all recorded SwiftUI scores")
