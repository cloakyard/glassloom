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
