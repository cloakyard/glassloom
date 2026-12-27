# Orbit during a drag and a rotation

On December 28, 2026, [Orbit](../../../../reference/Orbit/WebKit/Gestures.swift) ran in WKWebView on two fresh Xcode 27.3 (27C47) simulators. Both ran the same offline HTML with WebGL 2. WebGPU offered no adapter. Reduce Motion, increased contrast and Reduce Transparency were off.

| Simulator | DOM frames sampled | First panel readback, visible and changed | Graphics errors |
| --- | ---: | ---: | ---: |
| [iPhone 17, iOS 27.3](phone.json) | 592 | 256 of 256 | 0 |
| [iPad A16, iPadOS 27.3](pad.json) | 706 | 256 of 256 | 0 |

XCTest selected Frosted in portrait, pressed the seek thumb for 450 ms, dragged it at 180 pt/s and held it for 350 ms. It repeated the drag from Playing to Queue, returned to Playing, switched to light appearance, rotated into landscape, selected Clear and toggled Favorite. Both traces show live glass while the thumb lifts and the lens travels between tabs. The [checks](../../../../reference/Orbit/WebKit/replay.py) require the thumb to settle and the renderer to survive rotation.

An earlier iPhone run tapped the settings button while WebKit still reported a hittable 18 pt target. The page received no pointer down. The test now waits for two matching readings of the full button inside the correctly oriented viewport before each menu tap. This changes the test only.

These are synthetic touches and DOM samples. They leave physical touch latency, displayed frame cadence and [hosted WebGL memory failures](../../../../docs/roadmap.md) open. The simulator runtime comes from CoreSimulator. WebKit's user agent can report an older OS or a Mac.

## Check the saved runs

The HTML had SHA-256 `267de82ccdf323d91ac9fb9808b724a592036a143fc1c2f04b785a9b87e64221`. From the repository root, run the same assertions against both recordings.

```sh
python3 - <<'PY'
import json, runpy
from pathlib import Path

verify = runpy.run_path("reference/Orbit/WebKit/replay.py")["verify"]
folder = Path("evidence/interaction/convergence/orbit-webkit")
for name in ("phone", "pad"):
    trace = json.loads((folder / (name + ".json")).read_text())
    assert not any(trace[key] for key in ("contrast", "reducedMotion", "reducedTransparency", "graphics"))
    verify(trace)
PY
```
