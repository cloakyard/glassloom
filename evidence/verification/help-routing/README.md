# Help and guide routing on Mac, Linux, Windows and Web

**Representative HelpLink comparisons passed on all four platforms.** See the [Windows toolbar comparison](motion/windows/face/README.md), [Ubuntu layout and keyboard replay](motion/linux/README.md), [Web comparison](../help-web/README.md) and [Mac motion captures](motion/README.md). The first Windows Escape had only two intermediate levels. The first Ubuntu reveal with a cold cache took 168 ms to show a change. Both are recorded separately from the warm results.

The [SwiftUI HelpLink](../../../reference/interaction/HelpReference.swift) and the [Glassloom Almanac](../../../crates/glassloom/examples/almanac/scene.rs) now expose the same 24 × 24 pt desktop button. Glassloom previously measured 28 × 28 pt. Setting `GlassControlPresentation::Touch` reserves a 44 × 44 pt button in the same toolbar. The profile sets the face diameter, circular hit region and accessible bounds together.

On December 30, 2026, two [Mac replays](../../../reference/interaction/HelpReplay.swift) produced identical traces on the built-in 2× display of an Apple M2 Max running macOS 27.3.1 (26C91) with Xcode 27.3. Each replay opened and dismissed help four times in each layout, waiting 360 ms after each input.

1. Use AXPress on Calendar help twice, then on Done. The second Help request calls the action again and leaves the panel open. Done retains focus in Glassloom.
2. Click the center of Help with a synthetic Quartz pointer and press Escape.
3. Click Help 3 pt from its leading edge and click Done at three quarters of its width.
4. Click the center of Help twice. The second click dismisses the panel without calling the opener again.

| Observation | [SwiftUI](swiftui.json) | [Desktop](glassloom.json) | [Touch layout](glassloom-touch.json) |
| --- | --- | --- | --- |
| Help accessibility frame | 24 × 24 pt | 24 × 24 pt | 44 × 44 pt |
| Help action count after all four cycles | 5 | 5 | 5 |
| Center hit while open | Help | Help | Help |
| Focus while open | Window | Done | Done |
| Focus after dismissal | Window | Help | Help |

At each of ten checkpoints, the driver probed the center and points 1 pt inside and outside the four edges. All three layouts identified Help at the center and all four interior points, even with the panel open. None identified Help outside. The adjacent Desktop toggle in both Glassloom layouts was reachable at all five closed checkpoints. While the panel was open, its center returned the window.

The [SwiftUI](swiftui.log), [Glassloom Desktop](glassloom.log) and [Glassloom Touch](glassloom-touch.log) action traces agree. The three opening clicks and both AXPress requests each fired once. The final dismissal click fired no action. SwiftUI reported the window as focused throughout. Glassloom explicitly moves focus to Done and restores it to Help for keyboard operation.

The [Mac motion replay](motion/README.md) compares the held face, initial reveal, Escape during entry, reopening during dismissal and the developer motion override against SwiftUI.

## Nested Calendar and Session help

On December 30, 2026 two runs on the same M2 Max running macOS 27.3.1 (26C91) and Xcode 27.3 (27C47) produced byte-identical logs and accessibility snapshots. A second Help button inside Calendar help opens instructions about changing a session. This fixture uses two ordinary Glassloom popovers anchored to separate Help buttons. Both overlays live at the window level so the inner panel can draw beyond the first. The normal Almanac example remains a single panel.

| Check | [SwiftUI](nested/nested-swiftui.json) | [Desktop](nested/nested-desktop.json) | [Touch layout](nested/nested-touch.json) |
| --- | --- | --- | --- |
| Both Help buttons | 24 pt | 24 pt | 44 pt |
| Escape with only Calendar open | Closes Calendar | Closes Calendar | Closes Calendar |
| Hold Escape after opening Session | Both panels remained open | Only Calendar remained | Only Calendar remained |
| Two separate Escapes after opening Session | Both panels remained open | Closes Session, then Calendar | Closes Session, then Calendar |
| AXPress Back, then Done | Closes one panel per action | Closes one panel per action | Closes one panel per action |
| Focus after Back, then Done | Window both times | Session help, then Calendar help | Session help, then Calendar help |

The [driver](../../../reference/interaction/HelpReplay.swift) requires each opening click to hit the intended AXButton in the foreground app. It sends unmodified Quartz key presses directly to the process and samples after 400 ms. The initial single-panel Escape checks that the keyboard path works. With both panels open the SwiftUI run needed Back and Done before the next cycle. Glassloom keeps its one-layer-per-Escape behavior for keyboard users. This is an observed difference on this host.

For the held Escape check, the driver kept the key down through the first focus change, sent a Quartz autorepeat, then released the key. Both Glassloom layouts kept focus on Session help in the outer panel. A fresh Escape then returned focus to Calendar help. The 54 checkpoints include this repeat in all three runs.

In both Glassloom layouts, Space on the restored opener starts another cycle. Tab and Shift-Tab move between Session help and Done. Space opens Session, Tab stays on Back, and Space restores Session help. Tab followed by Space dismisses Calendar and restores its toolbar button. The [desktop](nested/nested-desktop.log) and [touch](nested/nested-touch.log) traces each record four Calendar requests and three Session requests. [SwiftUI](nested/nested-swiftui.log) reported window focus throughout, so the extra keyboard traversal runs only in Glassloom. This test covers synthetic clicks, key events and AXPress. Spoken feedback, physical touch and nested outside clicks remain unverified.

After building the SwiftUI reference, driver and Almanac as in [Repeat](#repeat), run the following in the same shell.

```sh
bin="${CARGO_TARGET_DIR:-target}/debug/examples/almanac"
"$out/replay" "$out/reference" "$bin" "$out/first" --nested
"$out/replay" "$out/reference" "$bin" "$out/second" --nested
diff -qr "$out/first" "$out/second"
python3 scripts/verify-help-routing.py --nested "$out/first"
```

## A partly covered opener

A separate [Almanac fixture](../../../crates/glassloom/examples/almanac/scene.rs) painted an opaque sibling over the leading half of Help, below the popover backdrop. Before opening, while open and after pressing Done, the driver probed both halves 3 pt from the button edges. The [previous result](before/glassloom-covered.json) exposed the covered half while open. In the [corrected result](glassloom-covered.json), the covered half returned the window at all three checkpoints. The visible half always returned Calendar help. AXPress opened the panel once and Done restored focus. Both full replays produced identical results.

The [popover](../../../crates/glassloom/src/popover.rs) records the ID of its own blocking hitbox and the clipped anchor bounds. If ordinary accessibility hit testing misses, the [button peer](../../../crates/glassloom/src/button_access.rs) checks the window, opener focus handle and anchor point. The [AppKit renderer check](../../../patches/gpui-0.2.2-mac-popover-hit.patch) then walks the painted hitboxes front to back. It must cross exactly that backdrop and reach the original button. Another blocking layer above or below the backdrop stops the search. Pointer input still dismisses the popover.

This replay covers a single popover, a partly occluded anchor and a visible sibling. It does not exercise a second overlay above the popover, live anchor scrolling or opening the panel in two windows at once.

## Web

The [public Web module](web.json) ran in Chromium, WebKit and Firefox on the same Mac. Playwright measured 24 × 24 CSS pixels at 688 × 484 with a fine pointer and 44 × 44 at 390 × 844 with touch enabled. All 18 sequences opened the named dialog, focused Done, dismissed once and restored focus to Calendar help. Enter, Space, Escape and click or tap were covered. Destroying the control restored the original Help label. [Guide navigation](../help-web/README.md) used the same build.

## Guide destinations

On December 30, 2026, [SwiftUI HelpLink with a destination](../../../reference/interaction/GuideReference.swift) exposed a 24 × 24 pt [AXButton with no AXURL](guide-swiftui.json) on the same Mac. We inspected the SwiftUI role and frame without following the link. Glassloom's `GlassLink::into_help()` keeps the accessible name and URL handler, and exposes a button with the same semantics. A text link still exposes the URL.

The first Mac test opened the replacement URL when a pointer pressed the original link and released after a change. On Ubuntu the [original text link](linux/before/guide-link.json) and [desktop Help](linux/before/guide-desktop.json) each fired 12 times during a single Space hold. [Touch-sized Help](linux/before/guide-touch.json) fired 11 times. Those counts include the first key down. The old fixture also moved focus away on every route change. The new fixture leaves the enabled stop focused so the final independent press exercises the same control.

| Host and input | Text link | Desktop Help | Touch layout |
| --- | --- | --- | --- |
| macOS 27.3.1, Quartz pointer, key events and AXPress | [AXLink](guide-link.json) | [24 pt](guide-desktop.json) | [44 pt](guide-touch.json) |
| Ubuntu 26.10 ARM64 in UTM, Xvfb, Openbox, Mesa software Vulkan, X11 pointer, keyboard and AT-SPI click | [Link](linux/guide-link.json) | [24 px](linux/guide-desktop.json) | [44 px](linux/guide-touch.json) |
| Ubuntu 26.10 ARM64 in UTM, headless Sway 1.12, Mesa software Vulkan, native Wayland virtual pointer, keyboard and AT-SPI click | [Link](linux/wayland/guide-link.json) | [24 px](linux/wayland/guide-desktop.json) | [44 px](linux/wayland/guide-touch.json) |
| Windows 11 ARM64 in UTM, pointer, keyboard and UI Automation Invoke | [Hyperlink](windows/guide-link.json) | [24 px](windows/guide-desktop.json) | [44 px](windows/guide-touch.json) |

Each layout uses one control ID and records 18 steps after the initial inspection. All URLs are intercepted locally. The checks compare the full destination, including the query and fragment, after each activation.

- Replacing a pressed URL, replacing it and restoring it, or disabling and re-enabling the same URL cancels the release. A fresh click and a repaint with the same enabled URL each open once.
- An accessibility action while the pointer is down opens once. Releasing the pointer adds nothing. An independent accessibility request still opens after another destination change.
- Holding Space opens once. Changing the destination while Space is down adds nothing. A fresh Space press after key-up opens the replacement. The Mac and Windows drivers post repeat events. X11 generates them during an approximately one-second hold.
- The [AppKit direct contact fixture](contacts.json) exercises a tap, cancellation, AXPress during contact, lift and a fresh tap on a [text link](link-tap.log), [desktop button](desktop-tap.log) and [touch layout](touch-tap.log). Each produced exactly three callbacks, at the first lift, AXPress and final lift.

On December 30, 2026, the same Linux ARM64 binary passed all 54 transitions on each of two private displays at 1×. A repeat with the [Linux font fix](../material-motion/linux/README.md) preserved the callbacks, targets and focus. The saved reports use the updated build. Xwayland was disabled. Sway reported a focused 360 × 340 px `xdg_shell` client. Both displays exposed the same AT-SPI frames of 65 × 16 px for the link, 24 × 24 px for desktop Help and 44 × 44 px for touch-sized Help. The text link reported each destination, while the two Help buttons kept the URL private. In all six runs Field notes remained focused at the first Space, through the hold and replacement, and at the next independent press. Each trace contains six opens and eight sample events.

The [verifier](../../../scripts/verify-help-routing.py) checks both event logs, the binary digest, native Wayland shell, AT-SPI focus and accessible frames. The comparison covers local routing with synthetic input. It does not establish SwiftUI URL dispatch or repeat policy, visual parity, physical touch, spoken feedback or nested guide routing. The [macOS Help Book study](book/README.md) separately checks default and explicit book routing in the system viewer.

### Replay guide input

Run these commands from a prepared checkout on macOS with Accessibility permission. The second build links the test-only contact driver. The regular consumer does not include it.

```sh
out=$(mktemp -d)
bin="${CARGO_TARGET_DIR:-target}/debug/examples/button_sizes"
ev=evidence/verification/help-routing
swiftc -parse-as-library reference/interaction/GuideReference.swift -o "$out/reference"
swiftc reference/interaction/HelpReplay.swift -o "$out/replay"
cargo build --locked -p glassloom --example button_sizes
"$out/replay" "$out/reference" "$bin" "$out/guides" --guides
xcrun clang -fobjc-arc -fmodules -c reference/interaction/DirectTouch.m -o "$out/direct.o"
cargo rustc --locked -p glassloom --example button_sizes -- -C "link-arg=$out/direct.o"
for profile in link desktop touch; do
    set -- --links
    [ "$profile" = link ] || set -- "$@" --guide
    [ "$profile" != touch ] || set -- "$@" --touch
    GLASSLOOM_APPKIT_REPLAY="$(cat "$ev/contacts.json")" "$bin" "$@" --scroll-controls > "$out/$profile-tap.log"
done
python3 scripts/verify-help-routing.py --guides "$out/guides" --contacts "$out"
```

On Ubuntu, install the [Linux build dependencies](../../../docs/integration.md) and provide Xvfb, xauth, Openbox, xdotool, Sway with swaymsg, the AT-SPI registry and Python bindings, D-Bus session tools and Mesa lavapipe. Run as a regular user. The [driver](../../../ports/linux/guide_input.py) opens a private display and session bus for each replay. The Wayland session uses one [virtual keyboard](../../../ports/linux/examples/fixture_keyboard.rs) for the full hold and key-up.

```sh
out=$(mktemp -d)
cargo build --locked --manifest-path ports/linux/Cargo.toml --example button_sizes \
    --example fixture_pointer --example fixture_keyboard
bin="${CARGO_TARGET_DIR:-ports/linux/target}/debug/examples/button_sizes"
scripts/check-guides-linux "$bin" "$out/x11"
scripts/check-guides-linux --wayland "$bin" "$out/wayland"
python3 scripts/verify-help-routing.py --linux "$out/x11" --wayland "$out/wayland"
```

## Repeated activation on Windows

Two [Windows 11 ARM64 runs](windows/host.json) on December 30, 2026 produced identical JSON and application traces. The guest ran build 26300.10251 at 96 DPI in UTM 5 on an M2 Max running macOS 27.3.1. Alongside the 54 guide steps, the [Windows driver](../../../ports/windows/help-routing.ps1) checked 15 Calendar states each in the [desktop](windows/calendar-desktop.json) and [touch](windows/calendar-touch.json) layouts.

In the earlier [desktop](windows/before/calendar-desktop.json) and [touch](windows/before/calendar-touch.json) traces a second Invoke gave Calendar help focus while Done was still visible. Escape could miss the panel. The [shared popover](../../../crates/glassloom/src/popover.rs) now restores focus to its initial control when the original opener has regained focus and that control still belongs to the panel. It leaves an ongoing edit inside the panel alone. Both repeated Invokes now keep Done focused. Escape returns focus to Help, Space reopens the panel and Space on Done dismisses it. Each layout logs eight opener actions. Clicking an already open trigger dismisses without a ninth action.

Run on an isolated, unlocked Windows desktop at 96 DPI. Both examples intercept their URLs locally. These traces cover synthetic pointer and keyboard input and UI Automation. Physical touch, Narrator, external guide dispatch and visual fidelity still need separate checks.

```powershell
cargo build --locked -p glassloom --features windows-glass --example button_sizes --example almanac
.\ports\windows\help-routing.ps1 -Examples .\target\debug\examples -OutputDirectory .\target\help-win
python scripts/verify-help-routing.py --windows target/help-win
```

## Repeat

Run `python3 scripts/verify-help-routing.py` to regrade the recorded observations. The following fresh replay requires [prepared dependencies](../../../docs/integration.md), macOS Accessibility permission, an uninterrupted foreground session and the path to an extracted Glassloom Web package.

```sh
cargo build --locked -p glassloom --example almanac
out=$(mktemp -d)
swiftc -parse-as-library reference/interaction/HelpReference.swift -o "$out/reference"
swiftc reference/interaction/HelpReplay.swift -o "$out/replay"
"$out/replay" "$out/reference" "${CARGO_TARGET_DIR:-target}/debug/examples/almanac" "$out/mac"
node site/scripts/test-help-routing.mjs "$GLASSLOOM_WEB_PACKAGE" "$out/web.json"
python3 scripts/verify-help-routing.py --mac "$out/mac" --web "$out/web.json"
python3 scripts/test_help_routing.py
```
