# Writing Desk on macOS, Windows and Ubuntu

[Results](results.json) · [Example](../../../crates/glassloom/examples/studio/scene.rs) · [Integration guide](../../../docs/integration.md#manage-document-and-utility-windows) · [Verifier](../../../scripts/verify-document-scenes.py)

Each replay follows a launcher, two editors, a floating utility and two standalone alerts. The 63 observations include 23 editor previews and 26 visits to the desk. The four runs produced 252 observations, 1,420 accessibility peer readings and 124 distinct images within their respective runs. Each observation stores the foreground title, window ID, number of windows, accessibility controls and the name of a lossless PNG. The PNG names identify the first occurrence of each distinct image within that run.

## What changed

The launcher now uses `GlassDocumentGroup::launch_scene`. Its New Draft button and shortcut check the same preparation policy. Cancelling preparation leaves the launcher ready to try again. Reopening a live document goes directly to the keyed editor, avoiding a scan of the other documents.

A Mac [preflight](mac-utility-before.json) found that GPUI placed Desk Tools at level 0 alongside Writing Desk. The [SwiftUI panel](../../interaction/apple-27/catalog/windows/README.md) uses level 3. The [utility presenter](../../../crates/glassloom/src/settings_window.rs) now assigns the AppKit floating level and requests hiding on deactivation. The [light](mac/light/states.json) and [dark](mac/dark/states.json) captures verify both native properties on every visit to Desk Tools. Glassloom focuses the slider for keyboard adjustment. The SwiftUI panel kept the desk key. Switching to another application and physically occluding the window remain untested.

## Recorded on December 30, 2026

| Host and input | States | New Draft press change in square points |
| --- | ---: | ---: |
| [macOS 27.3.1, Xcode 27.3](mac/host.txt), 2× light. GPUI pointer and keys, AppKit title bar button clicks | 63 | 2,042.5 |
| Same Mac, 2× dark | 63 | 2,057 |
| [Windows 11 ARM build 26300.10251](windows/host.json), UTM at 96 DPI. SendKeys, pointer, UI Automation, minimize and native close requests | 63 | 1,956 |
| [Ubuntu 26.10 ARM](linux/host.json), UTM at 1×. Software Vulkan, X11 in Xvfb, xdotool and AT-SPI | 63 | 2,026 |

The [Mac driver](../../../reference/interaction/StudioReplay.rs) uses visible windows and the regular GPUI renderer. It requests AppKit display updates between simulated events, takes a window-specific system capture and reads the key window’s accessibility peers. The grader converts images to sRGB and excludes the 33 pt Mac title bar. [Windows](windows/studio/states.json) captures the active client. [Ubuntu](linux/studio/states.json) also exposes peers from background editors. For minimized windows the X11 query counts only mapped windows, while Windows and macOS continue to count the desk.

The press metric counts pixels in a 115 × 44 pt button region that changed by more than 18 in any RGB channel from rest, divided by backing scale squared. Dragging outside and releasing both returned to zero on every host. This is a settled response measurement. These recordings do not measure presentation latency or frame pacing.

## SwiftUI comparisons and remaining differences

The [iPhone](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) reference runs used XCTest simulated touch and typing on iOS and iPadOS 27.3. The [catalog tests](../../../reference/catalog/CatalogTests.swift) passed the button, creation, document edit and dialog actions in both appearances. Only light mode includes the paired image comparisons for the changed document. The [Mac reference](../../interaction/apple-27/catalog/windows/README.md) uses SwiftUI scene actions, title bar clicks and accessibility increment on macOS 27.3.1.

| Behavior | Desktop result |
| --- | --- |
| New document and cancelled preparation | A disabled click and keyboard shortcut created no editor. The attempt indicator changed on cancellation. A [held button](mac/light/press.png) disarmed outside and the next click opened Draft 1. UI Automation and AT-SPI retained focus on the disabled button. AppKit reported no focused button until re-enabled. |
| Document identity and recovery | Cutting North into the private clipboard left Draft 1 dirty. Pasting into Draft 2, undoing to Lake, redoing, saving and reopening preserved the independent histories. Refocusing Draft 1 kept its edit. The [preview](mac/light/cut.png) and accessibility value are checked independently of one another. |
| Launcher and ordinary window | Minimizing the launch window activated the editor. Reopening restored the same desk identity. Native close removed the launcher alone. Recreating it preserved the dirty editor and its undo action. Windows may recycle handles after a close. |
| Utility and visibility | Two direct Show Tools clicks opened the panel with a keyboard toggle between them. The slider changed from 50% to 100%, then 0%, then 100%. Reopening restored maximum fill. AT-SPI also exposed Hide Tools while open. |
| Standalone alerts | Repeated activation reused the same window. Escape cancelled, Return accepted [Review](mac/light/review.png) and Return left [Clear](mac/dark/destructive.png) pending. Explicit confirmation reset the count, the next Review click incremented it again and Cancel left it intact. The checker compares both painted counters after dismissal. SwiftUI’s catalog covers the destructive choice in a modal alert. Glassloom’s standalone alert remains modeless. |

The [SwiftUI visibility experiment](../window-visibility/README.md) mounted the controls after the targets existed. Its button and menu commands alternated Show and Hide. Writing Desk now exposes the same title change on the editor’s visibility button. Each host clicked **Show Writing Desk** after minimizing the desk, restored the same window, closed it with a system action and clicked **Show Writing Desk** again. The editor retained its unsaved change and the button returned to **Hide Writing Desk**. This checks the button on AppKit, Win32 and X11. It leaves native menu presentation and compositors without minimize notifications open.

The recovery case stays inside one app session. [Folio](../folio/desktop/README.md) separately checks real files, conflicting destinations and cancellation. Process relaunch, crash recovery, guest dark appearance, cross-application ordering, physical input and screen-reader speech remain open.

## Repeat

Use Python with NumPy and Pillow. From the project root, run the archived checks and inject 21 deliberate faults.

```sh
python3 scripts/verify-document-scenes.py | diff -u evidence/verification/document-scenes/results.json -
python3 -m unittest scripts.test_document_scenes
```

For new runs, use unused output directories. Prepare the renderer with `sh scripts/prepare` and leave Writing Desk in front for both Mac appearances. The recorder captures only its own windows.

```sh
python3 scripts/verify-document-scenes.py --plan target/document-plan.json
python3 scripts/verify-document-scenes.py --mac target/document-mac
```

Transfer the plan and the matching Studio executable to one guest at a time. On Linux, run `bash scripts/capture-search-linux --studio target/document-plan.json target/document-linux /path/to/studio`. In Windows PowerShell run `ports/windows/search-panel.ps1 -Plan target/document-plan.json -OutputDirectory target/document-windows -Executable path/to/studio.exe`. Both drivers start the example with `--studio-study`. In that mode Command–P or Ctrl–P toggles creation availability. Command–K or Ctrl–K cancels the next preparation attempt. Copy each guest’s `host.json` and complete `studio` folder back under its output directory.

```sh
for host in mac linux windows; do
  python3 scripts/verify-document-scenes.py --captures target/document-check --archive "$host" "target/document-$host"
done
python3 scripts/verify-document-scenes.py --captures target/document-check
```
