# Dispatch on desktop

The [Dispatch inbox](../../../crates/glassloom/examples/dispatch/scene.rs) exercises the shipped swipe actions, presentation detents and full-screen cover in a 704 × 512 pt client. The [measurements](results.json) cover [68 steps](../../../scripts/verify-dispatch-layout.py) in each recording. The optional study flag hides the title bar and prints state for the verifier. All controls, app actions and rendered surfaces come from the example.

## What changed

- The [moving sheet replay](motion/README.md) catches the handle during entry and while changing stops. It checks the rendered grip against the pointer and the accessible action throughout both interruptions.

- The visible grip grew from 46 × 5 to 60 × 4 pt. Its hit region still spans the first 28 pt of the sheet. In the [earlier Mac frames](before/), all four comparisons with the new frames changed exactly 416 physical pixels each, confined to the handle. This includes the smallest and largest detents in both appearances.
- Home and End go directly to the first and last distinct heights. End during a drag takes ownership immediately. A later pointer release leaves the new selection in place.
- The [presentation session](../../../crates/glassloom/src/presentation.rs) resolves, sorts and merges available heights once per host height. The grip, release handlers and keyboard steps share the result. The [unit tests](../../../crates/glassloom/src/presentation.rs) check allocation reuse and resizing across two detents that temporarily coincide. No display speedup was measured.
- [Before the Windows fix](before/windows.json), UI Automation exposed only the dialog, hiding its own buttons from the client. The original replay stopped after 54 states when it could not invoke Read full. The [Windows bridge](../../../crates/glassloom/src/windows_access.rs) now places controls painted inside the body under that dialog. Explicit child groups stay together. A nested dialog becomes the active root. The test checks that the active sheet exposes exactly Read full and Close, the cover exposes Back alone, and all three UI Automation invocations complete.

## Evidence

The SwiftUI reference used [iPhone 17](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) simulators on iOS and iPadOS 27.3 (24C64) with XCTest simulated touch in light and dark appearances. The grader remeasures the [eight reference frames](../sheet-parity/native/) and checks [testPanels and testRowActions](../../../reference/catalog/CatalogTests.swift). The expanded grip measures 60 × 4 pt across both devices. The smaller phone grip measures 57.333 × 3.667 pt. Dispatch uses a single 60 × 4 pt grip and the host’s own stop heights. Its grip is centered 14 pt from the top to keep the existing hit region.

| Recording | Input and display | Visible sheet frames | Cover frames | Largest height error |
| --- | --- | ---: | ---: | ---: |
| [Mac light](desktop/mac/light/states.json) | GPUI events, AppKit actions, hidden Metal window at 2× | 32 | 5 | 0 pt |
| [Mac dark](desktop/mac/dark/states.json) | Same host and scale | 32 | 5 | 0 pt |
| [Windows 11](desktop/windows/dispatch/states.json) | SendKeys, pointer, UI Automation, 96 DPI | 32 | 5 | 0 pt |
| [Ubuntu 26.10](desktop/ubuntu/dispatch/states.json) | X11, xdotool, AT-SPI, software Vulkan at 1× | 32 | 5 | 0 pt |

On December 29, 2026 the [Mac](desktop/mac/host.txt) ran macOS 27.3.1 (26C91) on an Apple M2 Max with Xcode 27.3. [Windows 11 build 26300.10251](desktop/windows/host.json) and [Ubuntu 26.10](desktop/ubuntu/host.json) ran in separate ARM64 guests in UTM. Identical RGB frames share one PNG in each folder. Each state names its image.

### Detents and interaction

The SwiftUI check pulls down 42 pt and verifies the original stop after release. It then drags upward by 55% of the host height and verifies expansion. Dispatch replays those distances as 42 and 282 pt on the grip. The smaller stop stays at 176 pt, then the sheet reaches 456 pt. During a second drag it previews 376 pt with the prior selection intact and settles at 350 pt. Escape restores a drag from 302 to 456 pt. The grader measures the painted first itinerary marker independently of the grip and compares it with the expected height and button frames. It also checks that Frost changes the visible row and sheet.

### Reader and focus

Tab and Shift-Tab cycle between the grip and the two sheet buttons. The reader fills the host, blocks a click over Mirror and keeps focus on Back after a second Tab. Escape and Back restore Read full. The grader checks reader content, all four corners and focus, including the restored underlying sheet. On Windows the compositor rounds the window corners, so both outer edges are sampled 8 pt from each corner. The native test checks opening and closing a map. The nested reader and keyboard checks extend that sequence.

### Swipe actions

The [SwiftUI list](../swipe-motion/appearance/) places Pin on the leading edge and two actions on the trailing edge. Dispatch checks the same edge placement, mirrored order, visible text and command receipts. A 484 pt pull reverses to 16 pt without archiving. A vertical drag leaves the row in place. A 502 pt release archives the first message and Return opens the second. Reset restores the original painted list. Dispatch uses contiguous 88 pt slots, whereas the native touch reference uses separated rounded buttons. These measurements cover movement, placement and command delivery. Exact silhouette and release timing remain open.

## Limits

The recorded heights describe held and settled states. They do not establish native frame timing, overshoot, inertial handoff or physical touch response. The cover fills its host inside one window. Spoken announcements, alternate scale factors, dark guest rendering and off-thread or deferred custom accessibility nodes remain unverified. The Mac client reads AppKit action peers with Increase Contrast and Reduce Transparency off. It does not expose a separate sheet grip or inbox row peer in this fixture. Ubuntu reports row focus through AT-SPI. On macOS and Ubuntu the underlying buttons remain in the accessibility tree during the cover. Keyboard and pointer isolation were checked separately from assistive traversal.

## Repeat

From the repository root, run the recorded checks with Pillow and NumPy installed.

```sh
python3 scripts/verify-dispatch-layout.py
python3 scripts/test_dispatch_layout.py
cargo test --locked -p glassloom --lib presentation::tests
```

For a fresh run use a new directory. On macOS prepare the local inspection workspace and run the following commands.

```sh
python3 scripts/verify-dispatch-layout.py --plan target/dispatch.json
python3 scripts/verify-dispatch-layout.py --mac target/dispatch/mac
```

Build the Dispatch example for both guests and copy the plan to each guest. On Windows run the following command in an interactive PowerShell session at 96 DPI.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\dispatch.exe -Plan .\dispatch.json -OutputDirectory .\windows
```

On Ubuntu use the isolated software Vulkan runner.

```sh
bash scripts/capture-search-linux --dispatch dispatch.json ubuntu /absolute/path/to/dispatch
```

Copy the two guest output directories, including host metadata, beside the Mac directory. Run `python3 scripts/verify-dispatch-layout.py --captures target/dispatch`. Add `--archive target/dispatch-compact` to save a smaller lossless copy in a new directory.
