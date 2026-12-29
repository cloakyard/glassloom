# Share previews on the desktop

On December 30, 2026 the [Postcard example](../../../crates/glassloom/examples/postcard/scene.rs) opened four reviews per run. A pointer press opened the image and URL, Space opened the combined artwork and text, and Escape dismissed each. Across 48 checkpoints the same window stayed open and all 16 cancellations returned focus to Share. The application supplied a local test destination. No recipient was selected and no clipboard action ran.

## Comparison with SwiftUI

The [iPhone 17 and iPad A16 captures](../share-preview/README.md) used iOS and iPadOS 27.3 and XCTest simulated touch. With both sources available, SwiftUI displayed the icon in the same 64 pt slot as a photo. The second Postcard item sets the icon first and supplies a landscape last. A shoreline sample distinguishes the two renderings. The photo uses a centered square crop, cached once per source. Both images have rounded corners. The title changes when the custom preview replaces a fallback, and the payload line stays the same.

| Run and input | Photo | Both sources | Text | URL | Lowest text / URL overlap |
| --- | --- | --- | --- | --- | --- |
| [macOS 27.3.1](mac/host.txt), light, GPUI pointer and keys, AppKit peers at 2× | [Photo](mac/light/image.png) | [Icon](mac/light/icon.png) | [Text](mac/light/text.png) | [URL](mac/light/url.png) | 0.894 / 0.962 |
| Same Mac, dark | [Photo](mac/dark/image.png) | [Icon](mac/dark/icon.png) | [Text](mac/dark/text.png) | [URL](mac/dark/url.png) | 0.894 / 0.962 |
| [Windows 11 ARM](windows/host.json), UTM, 96 DPI, pointer, SendKeys and UI Automation | [Photo](windows/postcard/image.png) | [Icon](windows/postcard/icon.png) | [Text](windows/postcard/text.png) | [URL](windows/postcard/url.png) | 0.892 / 0.966 |
| [Ubuntu 26.10 ARM](linux/host.json), UTM, software Vulkan, X11 in Xvfb, xdotool and AT-SPI at 1× | [Photo](linux/postcard/image.png) | [Icon](linux/postcard/icon.png) | [Text](linux/postcard/text.png) | [URL](linux/postcard/url.png) | 0.896 / 0.929 |

The [verifier](../../../scripts/verify-postcard-preview.py) locates the SwiftUI image slot by color, samples the same region in the native text and URL captures and normalizes the slot to 64 × 64. It compares dark glyph pixels inside the central 44 × 44 using the Dice coefficient. Each score above is the lower of the two device comparisons. The acceptance floor is 0.84. This measures symbol shape. It excludes the title, transitions and the surrounding system sheet. Postcard retains a payload line even with a custom title. Guest dark appearances, speech and installed share destinations remain open. The [earlier clipboard replay](../../../docs/research.md#sharing-in-postcard) uses the original smaller icon.

## Replay and capture

Run from the repository root with NumPy and Pillow installed.

```sh
python3 scripts/verify-share-preview.py
python3 scripts/verify-postcard-preview.py
python3 -m unittest scripts.test_postcard scripts.test_postcard_preview
```

For fresh recordings, use unused output directories. Prepare the Mac with `sh scripts/prepare`. Run the following two commands on it.

```sh
python3 scripts/verify-postcard-preview.py --plan target/postcard-plan.json
python3 scripts/verify-postcard-preview.py --mac target/postcard-mac
```

Transfer the plan and the Postcard binary to each guest in turn. Use `ports/windows/search-panel.ps1 -Plan target/postcard-plan.json -OutputDirectory target/postcard-windows -Executable path/to/postcard.exe` on Windows and `bash scripts/capture-search-linux --postcard target/postcard-plan.json target/postcard-linux /path/to/postcard` on Linux. Copy each output directory back with its host metadata, actions, states and frames.

```sh
for host in mac linux windows; do
  python3 scripts/verify-postcard-preview.py --captures target/postcard-check --archive "$host" "target/postcard-$host"
done
python3 scripts/verify-postcard-preview.py --captures target/postcard-check
```
