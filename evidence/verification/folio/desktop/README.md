# Folio on the desktop

[Results](results.json) · [Public scene](../../../../crates/glassloom/examples/folio/scene.rs) · [Earlier multi-window and GTK portal checks](../../../interaction/folio/README.md) · [Web launcher](../../document-launch/README.md) · [Browser transfers](../../file-transfers/README.md)

## Two files called 2.txt

Open the [occupied destination](mac/light/occupied.png). The launcher now shows **2.txt · Shelf** and **2.txt · Archive**. Selecting the [Shelf row](mac/light/shelfRow.png) shows the Notes text. Selecting the [Archive row](mac/light/archiveRow.png) shows the Plan text. The grader compares the painted titles and previews as well as the paths and final bytes. Conflicting export, rename and move requests all leave the original files intact.

A second bug appeared after a rejected rename. Switching to Notes left no focused button, then reopening a recent document sometimes brought back the stale Rename focus. See the previous [Mac](mac-before.json) and [Debian preflight](debian-before.json) peer snapshots. When the new selection removes a focused Rename control, Folio now returns focus to Notes. On Windows, invoking Copy and Paste via UI Automation subsequently focuses each requested button. On Mac and Ubuntu the accessibility actions retain Notes focus.

## Evidence from December 29, 2026

Each run uses the same 72 steps in a 696 × 430 pt client area and a fresh sample folder. The 288 states include 3,170 observations of mounted controls. The six files per run include River.txt and Ridge.md, the rejected CSV, two different documents called 2.txt and an exported clipping. Each disk record maps the relative path to the exact bytes in hexadecimal.

| Host and input | States | Control observations | Files |
| --- | ---: | ---: | --- |
| [macOS 27.3.1, Apple M2 Max](mac/host.txt), hidden Metal window at 2×. Injected pointer, keys and AppKit accessibility actions in [light](mac/light/states.json) and [dark](mac/dark/states.json) | 144 | 1,578 | [Light](mac/light/disk.json) · [Dark](mac/dark/disk.json) |
| [Windows 11 ARM, build 26300.10251](windows/host.json), UTM at 96 DPI. [Pointer, SendKeys and UI Automation](windows/states.json) | 72 | 796 | [Windows](windows/disk.json) |
| [Ubuntu 26.10 ARM](ubuntu/host.json), UTM with software Vulkan and Xvfb at 1×. [xdotool and AT-SPI](ubuntu/states.json) | 72 | 796 | [Ubuntu](ubuntu/disk.json) |

The grader checks button and toggle names, roles, values, availability, bounds, overlap and focus after every action. It checks the selected file, recent order, messages, preview backgrounds, editor changes and paste feedback independently. The Mac probe reads AppKit buttons and checkboxes. It verifies the inline editor through its pixels and the submitted name. The guests also expose a focused text field and its value. The grader verifies the accessible message, preview title, body and location against the expected file at each step.

## SwiftUI comparison

The [iPhone 17](../../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../../interaction/apple-27/catalog/0.3/sequence/iPad.json) references use XCTest touch and typing on iOS 27.3 and iPadOS 27.3 in light and dark. The replay checks their recorded outcomes for each role. Folio uses real files in a sample directory and a private text clipboard.

| Native observation | Folio checks |
| --- | --- |
| DocumentLaunchView keeps creation available after cancellation | Start with empty recents, select Plan, cancel saving and try again. Select Notes and return to saved previews by name. Folio creates drafts immediately, so the cancellation point is the save step. |
| fileImporter, fileExporter and fileMover allow cancellation. The source survives a cancelled move | Cancel all three, then retry. Reject a mixed text and CSV batch before accepting two text files. Preserve both existing payloads after a destination conflict. |
| RenameButton dispatches a rename request. EditButton enters and leaves editing | Escape cancels the selected filename. Return replaces the stem and preserves the extension. Edit becomes Done, selection enables Forget, and removing a shortcut leaves the file intact. |
| [Supported PasteButton text](../../../interaction/apple-27/catalog/0.3/paste/accepted/README.md) produces 1, 1, 2 and 3 deliveries after a tap, an outside release, a hold and a final tap | Match those counts with the private clipboard. A separate accessibility press delivers a fourth copy. Export the original clipping and compare its bytes to Ridge.md. |
| [Unsupported native content](../../../interaction/apple-27/catalog/0.3/paste/README.md) leaves the delivery count at zero | Empty Paste also delivers nothing. Folio disables the empty action. The native unsupported-content sample reports an enabled accessibility button. |

SwiftUI’s Paste button returned to its initial pixels in all four recorded states after contact. The [grader](../../../../scripts/verify-folio-desktop.py) checks the ten saved device crops per appearance at the recorded accessibility bounds, including the initial samples. The desktop grader measures the mean absolute change per RGB channel on a 0–255 scale inside the same 80 × 39 pt crop within each run. Both presses must differ from rest by more than one and six released or disarmed states must differ by less than one. The smaller change across two presses ranged from 8.958 to 9.810 across runs. All six disarmed or released crops returned exactly to rest on each host. See the [press](mac/light/press.png) and [release](mac/light/paste.png).

These comparisons cover launcher behavior and the mounted desktop controls at the tested size. They leave adaptive browser layout, native provider dialogs and permissions, cross-volume moves, system pasteboard permissions, multiple paste items, guest dark appearance, screen-reader speech, physical touch and frame-by-frame motion timing open.

The original 40-action desktop recordings and Linux portal captures still pass their own graders. Those checks cover the second Reader window and the GTK provider.

## Repeat the checks

Use Python with Pillow and NumPy from the repository root. Regrade the archived runs and test the checker with deliberately altered evidence.

```sh
python3 scripts/verify-folio-desktop.py | diff -u evidence/verification/folio/desktop/results.json -
python3 -m unittest scripts.test_folio_desktop
python3 scripts/verify-folio.py
python3 scripts/verify-folio-portal.py
```

For new runs, choose unused output directories. Generate the plan once and transfer it to each guest.

```sh
python3 scripts/verify-folio-desktop.py --plan target/folio-plan.json
python3 scripts/verify-folio-desktop.py --mac target/folio-mac
```

On Linux run `bash scripts/capture-search-linux --folio target/folio-plan.json target/folio-ubuntu /path/to/folio`. In Windows PowerShell run `ports/windows/search-panel.ps1 -Plan target/folio-plan.json -OutputDirectory target/folio-windows -Executable path/to/folio.exe`. Use a dedicated guest desktop. The drivers set the study flag and create fresh sample files. Keep each guest's `host.json` and the complete `folio` subdirectory.

Copy the output directories back under `target`. The archiver validates each run and stores duplicate RGB frames once within each appearance.

```sh
for host in mac windows ubuntu; do
  python3 scripts/verify-folio-desktop.py --captures target/folio-audit --archive "$host" "target/folio-$host"
done
python3 scripts/verify-folio-desktop.py --captures target/folio-audit
```
