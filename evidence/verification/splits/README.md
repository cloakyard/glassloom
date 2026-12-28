# Horizontal and vertical split views

On December 28, 2026, we compared HSplitView and VSplitView with Glassloom on macOS, Linux, Windows and Web. The representative check covers two panes, a one-point divider and direct resizing. The [grader](../../../scripts/verify-split-parity.py) checks all eight pairs. Neither divider uses a glass fill or a release spring in the SwiftUI reference.

## SwiftUI reference

The [two-axis fixture](../../../reference/interaction/SplitReference.swift) uses 400 × 88 pt columns and 400 × 208 pt rows. The [original light and dark frames](../../interaction/splits/results.json) came from a key window at 2× on macOS 27.2.1, with standard contrast, motion and transparency. The [15 pointer positions](../../../reference/interaction/splits.steps) include both grabs 2 pt from the center, misses at 6 pt, reversals from a fresh grip and all four minimums.

The [new Accessibility capture](swiftui.json) on macOS 27.3.1 (26C91) used the same fixture in Aqua at 2×. It used synthetic AppKit mouse events, targeted key events and an [external Accessibility client](../../../reference/interaction/SplitGripAX.swift). Each held position received two movement samples before the client read the splitter. These are positions during a drag. They do not measure presentation latency.

| Leading pane | Start | Halfway | Held | Released | Return with a new press |
| --- | ---: | ---: | ---: | ---: | ---: |
| Width in points | 199.5 | 214.5 | 229.5 | 229.5 | 199.5 |
| Height in points | 103.5 | 112.5 | 121.5 | 121.5 | 103.5 |

The two SwiftUI AXSplitter elements reported vertical and horizontal orientations, writable values, the full available span and disabled state. With Keyboard Navigation off, Tab, Shift-Tab and a direct focus request left both unfocused. Arrows left both sizes unchanged. Glassloom keeps the same axis and leading value while adding a keyboard stop, eight-point steps, accessible names and the actual pane limits. This is an intentional accessibility difference. The [early return experiment](early-return.json) moved back within the original simulated press and the native readout stayed at the far position. That input path remains unresolved.

## Results by platform

The desktop pixel checks regraded the original PNGs. Each full-span divider measured one logical point. Maximum position error was 0.5 pt at 1× and zero at 2× for both axes.

| Platform | Appearance and input | Motion, keyboard focus and accessibility |
| --- | --- | --- |
| macOS | 30 paired SwiftUI and GPUI states across both appearances at 2×. | [Metal replay](../../macos/inspection/split-focus/README.md) measured 48 pt of live travel and 64 pt on release with one change per axis. The [22-step external AX replay](../../interaction/splits/macos/accessibility/splits.json) on macOS 26.7.3 checks nested focus transfer, arrows, writable bounds and notifications. |
| Linux | 192 frames across X11 and Wayland, light and dark, 1× and 2× with llvmpipe. | Each run checks 24 AT-SPI states including seven keyboard steps and two external writes. [X11](../../interaction/splits/x11-motion.json) and [Wayland](../../interaction/splits/wayland-motion.json) showed 8–10 distinct positions along each reversal. Orca repeated splitter roles during movement. |
| Windows | 48 [live window states](../../interaction/splits/windows/light/results.json) in light and dark at 96 DPI include UI Automation focus, keys and numeric writes. | [16 injected contact states](../../windows/arm64/desktop/contacts/splits/ranges.json) on Windows 11 ARM64 in UTM check both preview positions, cancellation, reversal, late release and keyboard adjustment against the painted divider. |
| Web | [288 new packaged frames](web.json) in headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1. Playwright supplied mouse and keyboard input at 1× and 2× in light and dark. | All 48 midpoint and full-travel readings matched SwiftUI. Focus and range checks passed at all 24 positions per run. [Orca](../../web/splits-access.json) read the named splitters. On WebKitGTK, AT-SPI exposed the correct sizes but Orca omitted updated numbers. |

### Focus appearance

The first Chromium replay showed a blue keyboard highlight during pointer resizing. The splitter now requests pointer focus without a ring. The first keyboard adjustment still restores the highlight. The light 1× column rule changed from RGB (137, 186, 239) to (229, 229, 229) during the grab.

| Earlier pointer | Revised pointer | Keyboard |
| --- | --- | --- |
| ![Tinted pointer grip](grip-before.png) | ![Neutral pointer grip](grip-after.png) | ![Highlighted keyboard adjustment](key-after.png) |

Physical timing, additional Windows scales, native Keyboard Navigation on, repeated spoken roles, VoiceOver, Narrator and full numeric speech remain follow-ups. The platform replays use different drag distances for the additional motion checks. Only the Web replay follows the new native midpoint samples directly.

## Repeat the checks

Run from the repository root with the measurement environment and the site's Playwright browsers installed. The first command grades the saved evidence. The remaining steps test a newly built Web package.

```sh
python3 scripts/verify-split-parity.py
node ports/web/build.mjs target/split-package
node site/scripts/test-split-parity.mjs target/split-package > target/split-run.json
python3 scripts/verify-split-parity.py --web target/split-run.json
```

For a fresh native run, use a foreground 2× Mac with Accessibility access. The client sends mouse commands through a named pipe to the fixture alone. Keep the fixture in front through the key tests.

```sh
(
  set -e
  work=$(mktemp -d "$PWD/target/split-grip.XXXXXX")
  xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/SplitReference.swift \
    -target "$(uname -m)-apple-macos26.0" -o "$work/native"
  xcrun swiftc reference/interaction/SplitGripAX.swift -o "$work/access"
  mkfifo "$work/input"
  "$work/native" "$work" light --grip < "$work/input" &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  exec 5> "$work/input"
  sleep 1.2
  "$work/access" "$pid" 3> "$work/input" > "$work/swiftui.json"
  echo "$work/swiftui.json"
)
```
