# Close Settings immediately after editing

On December 27, 2026, the 0.3 Library example passed ten checkpoints in each
of eight desktop configurations. The [light](light/results.json) and
[dark](dark/results.json) results include changed pixel counts and PNG hashes
for X11 and Wayland at 1× and 2×. These were isolated Debian 13.8 ARM64
displays in Docker with Mesa software Vulkan, Xvfb and Openbox or headless
Sway. See the [example recording](light/x11-1/observations.json) for the
AT-SPI observations.

1. Filter to **p**, select Pine and shrink the window from 680 to 580 logical
   pixels. The selected row and its title stay fixed.
2. Open Settings with Ctrl-comma. Send Ctrl-A, **atlas** and Ctrl-W in
   one xdotool or wtype invocation. The returned window still shows
   [Pine and the original filter](light/x11-1/returned.png). Typing **z**
   changes no pixels.
3. Expand the window. Open Settings by invoking its button. The new
   [editor](light/x11-1/reopened.png) reads **atlas**. Repeat the edit and
   close with **shore**. The owner keeps Pine and ignores **z** again.
4. Ctrl-F, Ctrl-A and **k** restore text input. Only [Lake](light/x11-1/refocused.png)
   remains, the selection clears and the profile stays **shore**.

The [driver](../../../../ports/linux/library.py) waits for a visible window
before sending input. With a cold X11 display we saw AT-SPI report Pine
while the first visible frame still showed Lake. The
[grader](../../../../scripts/verify-library-settings-fast-close.py) checks
the PNGs alongside the active window, role, entry text and results. The
pixels changed by the first edit in the Library summary must lie in the
same positions as those in the reopened Settings summary. The grader
checks the actual words through AT-SPI. It does not OCR the screenshots.
Each capture follows a settling delay. A compositor can dispatch the last
letter and close separately, unlike the forced same-update
[Mac replay](../../../macos/inspection/library/README.md).

## Repeat

On Linux with the [test packages](../../../../ports/linux/Dockerfile), run as
a regular user from the repository root.

```sh
./scripts/prepare-linux
GLASS_APPEARANCE=light ./scripts/compare-studio-linux --library-settings-fast-close
GLASS_APPEARANCE=dark ./scripts/compare-studio-linux --library-settings-fast-close
```

The Docker entry point is
`GLASS_APPEARANCE=light ./scripts/compare-linux --library --settings-fast-close`.
Repeat with `dark`. Run `PYTHONPATH=scripts python3 -m unittest test_library_settings`
to grade the saved 1× X11 example and check that stale screenshots and
misrouted input are rejected. Physical keyboards, hardware graphics,
screen readers and packaged apps remain to be checked.

## Visible SwiftUI and Glassloom windows

On macOS 27.3.1 (26C91), M2 Max, at 2×, both apps passed the [same ten
checks in light and dark](macos/results.json). The driver sent process-targeted
Command shortcuts and keystrokes and used AXPress to invoke buttons. It read
AX text values and captured individual windows with ScreenCaptureKit. SwiftUI
reused the Settings window. Glassloom created a fresh window on each open.
Both returned keyboard focus to the original Library, preserved the profile
and ignored the stray key after each close.

The [initial layout](macos/before.png) placed the changed profile text
[66 points below its position in Library](macos/before.json), compared with
70 in SwiftUI. The form now uses eight-point spacing and accounts for
the extra tracking area around the slider. The [updated panel](macos/light/gpui/opened.png)
and the [SwiftUI panel](macos/light/swiftui/opened.png) both measure 70 in
both appearances. This is a relative vertical offset between two window
captures, including each window's chrome. It does not quantify optical
similarity. The focus ring, field border and thumb shadow still differ.

The grader registers the changed glyphs across the two windows within each
app and requires the two apps to agree on the offset. It allows one level
of compositing noise on unchanged pixels and requires at least 95% overlap
of the changed glyph masks. The observed overlap was 100% in SwiftUI and
100% and 99.385% in Glassloom. The keystrokes have no deliberate pause
between the last character and close. The OS still controls dispatch timing.

Run on a 2× Mac desktop with Accessibility and Screen Recording permission,
Pillow and a US keyboard layout. To grade the archived pairs, run only
the second command.

```sh
./scripts/compare-library --settings-fast-close
python3 scripts/verify-library-settings-fast-close.py evidence/interaction/library-settings-return/fast-close/macos --macos
```

## Windows replay

The Windows job runs the following steps with 96 DPI and light appearance.
It reads the active UI Automation edit value, checks each window handle
and compares the captured profile changes. The saved Windows samples test
the reader independently. A live run is required to validate rapid close.

```powershell
python ports/windows/library.py --settings-fast-close target/debug/examples/library.exe target/windows-study/settings-fast-close
python scripts/verify-library-settings-fast-close.py target/windows-study/settings-fast-close --windows
```
