# PasteButton with unsupported content

**No paste was delivered in four runs.** On December 28, 2026, Xcode 27.3
(27C47) ran a SwiftUI page on fresh iOS and iPadOS 27.3 (24C64) simulators.
Each portrait run used standard motion, transparency and contrast. XCTest
tapped the center of Paste, then held that point for 0.6 seconds. The visible
paste and save counts stayed at zero after each contact. Tapping the adjacent
Save route button increased only its count to one.

| Device | Light | Dark | Paste bounds in pixels | Center in points |
| --- | --- | --- | --- | --- |
| [iPhone 17](iPhone/interactions.json) | [Passed](iPhone/light/contacts.txt) | [Passed](iPhone/dark/contacts.txt) | 262 × 103 | 201.0, 395.8 |
| [iPad A16](iPad/interactions.json) | [Passed](iPad/light/contacts.txt) | [Passed](iPad/dark/contacts.txt) | 174 × 69 | 410.0, 540.8 |

Paste looked muted, yet XCTest reported `isEnabled == true` in all four runs.
The RGB pixels within its accessibility frame were identical before the
contacts and after Save in each pair. Compare the [initial iPhone state](<iPhone/light/testUnsupportedPaste Unsupported content.png>)
with the [final state](<iPhone/light/testUnsupportedPaste After unsupported contacts.png>).
The eight original screenshots and excerpts of the XCTest event logs are in
the device and appearance folders. The images do not show the middle of the hold.

## Why check delivery

The first [phone](iPhone-initial.json) and [tablet](iPad-initial.json)
attempts failed before contact in both appearances. They assumed the
accessibility element would report disabled. Declaring a random exported
type also generated a missing declaration warning. The [revised page](../../../../../../reference/catalog/Catalog.swift)
creates a dynamic type from a fresh UUID filename extension. The
[test](../../../../../../reference/catalog/CatalogTests.swift) records the
accessibility state and verifies the callback count directly.

SwiftUI manages type availability. The fixture never writes or reads
clipboard contents, loads a provider or changes pasteboard synchronization.
The simulators were disposable. Host pasteboard isolation was unverified.
A [separate study with supported text](accepted/README.md) uses a fresh
simulator pasteboard. Permission handling, multiple items, hardware touch
and the Glassloom ports remain untested here.

## Repeat

Follow the [catalog setup](../../../../../../reference/catalog/README.md)
and run from the repository root. Neither command requires clipboard setup.

```sh
./scripts/compare-catalog iPhone --interactions --screenshots --test testUnsupportedPaste
./scripts/compare-catalog iPad --interactions --screenshots --test testUnsupportedPaste
```

The [earlier full run](../sequence/README.md) covered 122 targets.
To check that run and this separate case together, use the four receipts
below. The initial failures use an earlier plan and stay separate.

```sh
p=evidence/interaction/apple-27/catalog/0.3
python3 scripts/audit_interactions.py \
  --interactions "$p/sequence/iPhone.json" --interactions "$p/sequence/iPad.json" \
  --interactions "$p/paste/iPhone/interactions.json" --interactions "$p/paste/iPad/interactions.json"
```

To compare the archived button pixels, use Python and Pillow. The bounds
below are the recorded accessibility frames rounded to device pixels.

```sh
python3 - <<'PY'
from pathlib import Path
from PIL import Image, ImageChops

root = Path("evidence/interaction/apple-27/catalog/0.3/paste")
for device, box in [("iPhone", (472, 1136, 734, 1239)), ("iPad", (733, 1047, 907, 1116))]:
    for mode in ("light", "dark"):
        button = []
        for state in ("Unsupported content", "After unsupported contacts"):
            with Image.open(root / device / mode / f"testUnsupportedPaste {state}.png") as image:
                button.append(image.crop(box).convert("RGB"))
        assert ImageChops.difference(*button).getbbox() is None, (device, mode)
        print(device, mode, button[0].size, "identical")
PY
```
