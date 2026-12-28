# Ubuntu ARM64 on a GNOME desktop

Glassloom 0.3.0-dev.1, December 27, 2026. Ubuntu 26.10, kernel 7.3.0-23-generic aarch64, Mesa 26.2.4, GNOME Wayland with XWayland at 1×, 1280 × 800, system animations on. UTM 5.0.9 ran on an M2 Max with macOS 27.3.1. The pinned Linux ARM64 build container produced the development binaries. The guest ran the window and Vulkan probes. The final 397 Rust tests passed in the container with the software flag both on and off.

Ubuntu ARM64 with Mesa lavapipe in UTM is the [0.3 Linux validation target](../../../docs/roadmap.md#release-milestones). The [Aperture follow-up](../aperture/README.md#ubuntu-arm64-in-utm) covers live lens input on Wayland and XWayland at two client scales. Physical GPU timing, monitor changes and touchscreen delivery remain separate.

## Driver selection and teardown

**Use the [software Vulkan instructions](../../../docs/integration.md#ubuntu-arm64-in-utm) for this VM.** The first [Venus run](lifecycle.json) printed 800 matching frames and then [aborted](lifecycle.log). The window replays also aborted. Restricting the Vulkan loader to lavapipe alone allowed GPUI to choose virgl OpenGL. The VM process crashed during the Wayland menu probe. The host crash report showed a fault in the shader compilation path through `vrend_compile_shader` and `glGetShaderInfoLog`. The crash required a guest restart. No hardware acceleration results count here.

The [software run](sw-life.json) exited [cleanly](sw-life-status.txt). All 800 frame comparisons matched over 100 resize cycles. For the 3840 × 2160 snapshot the base allocation was 33,177,640 bytes and the full chain took 44,198,440 bytes. The idle state had three allocations using 524,568 bytes. This checks resource use and output. Frame rate remains unmeasured.

To check the original reports on any host, run from the repository root.

```sh
python3 scripts/check-ubuntu-vulkan.py evidence/interaction/ubuntu-arm --discarded
```

To collect a fresh lifecycle report after [preparing Linux](../../../docs/integration.md#ubuntu-arm64-in-utm), use a new directory. Never repeat the discarded driver paths to reproduce this check.

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu --example backdrop_regions
out=$(mktemp -d)
status=0
./scripts/ubuntu-software-vulkan target/ubuntu/debug/examples/backdrop_regions --lifecycle \
    > "$out/sw-life.json" 2> "$out/sw-life.log" || status=$?
echo "$status" > "$out/sw-life-status.txt"
python3 scripts/check-ubuntu-vulkan.py "$out"
```

## Focus and accessible actions

All [four AT-SPI probes](atspi.json) passed. Both client types exposed **Soundings** as a toggle button. Two clicks produced off → on → off and exactly two callbacks. **Glass strength** exposed a range of 0–100 in steps of 5. A request for 73 produced 75. Both clients accepted 0, 5, 100, 95 and 50 and kept focus. The report includes the two binary hashes and requested driver. These are accessibility actions. They cannot establish the wording or timing of spoken feedback.

The normal bus had accessibility disabled. On this image the status object exposes `IsEnabled` and lacks `ScreenReaderEnabled`. The [private session launcher](../../../scripts/ubuntu-atspi-session) enabled accessibility and started the registry for this test alone. The live Wayland and XWayland displays stayed in use. The guest had dbus-broker, so the probe used the Ubuntu dbus-daemon package extracted into a temporary directory. The desktop settings did not need to change.

```sh
python3 scripts/verify-ubuntu-atspi.py evidence/interaction/ubuntu-arm/atspi.json
```

## Resting thumbs on white

UTM keyboard and mouse input filtered Place Library to `la` (three matches) and selected Lagoon. Opening Settings, changing the profile to Field, turning previews off, choosing Large and clicking the 75% tick updated the main window. Closing Settings left the filter and Lagoon selection in place. This used the in-memory example settings.

The slider's white resting cap had no visible top or bottom boundary. The same code now paints a soft shadow behind the slider and switch. It fades with the cap after the lens has sampled its backdrop. Increased contrast keeps its existing path.

| [SwiftUI at 2×](../library-settings/light/swiftui/opened.png) | Ubuntu Wayland at 1× |
| --- | --- |
| Resting slider, initial profile | [Before](thumb-before.png) · [After](thumb-after.png) |
| [Switch off, Large selected](../apple-27/settings/light-swiftui.png) | [After editing](settings-new.png) |

The guest crops contain the 440 × 218 window body. The [comparison](../../../scripts/check-ubuntu-thumbs.py) aligns each window on the blue track. It compares mean RGB intensity in sixteen 6 × 1 pt strips outside the center of the resting slider, eight on each side vertically. Mean absolute error fell from **6.422 to 2.880** on a 0–255 scale. This measures one slider at 50% in light mode. The lower edge is still lighter than SwiftUI. The edited screenshot shows the switch and slider together. The SwiftUI slider there is lifted, so it is excluded from this score.

```sh
python3 scripts/check-ubuntu-thumbs.py
```

The [XWayland opening](x-settings.png) differed from Wayland at 21 of 95,920 RGB pixels by at most one level. The [edited XWayland view](x-settings-new.png) matched exactly. This compares the client area only. The [return to the library](library-return.png) shows the retained query, selection and changed preferences. The 0.3 Library binary used for these final checks had SHA-256 `e0df6e04cdef81d3938c5301220846dd2bfc0d4f5cb352f6e17fd2d4e2a793ab`.

## Desktop replays

Both clients completed all eight sequences on the GNOME desktop. The [recorded session](session.json) identifies the final ARM64 binary and each stdout file by SHA-256. Each companion log retains the selected adapter line. All sixteen stdout hashes matched the preceding run before the shadow change. The contacts exercise the GPUI mapper and recognizer with synthetic events in live windows. The driver waits for activation before starting the sequence and asks GNOME to activate a mapped XWayland window once if needed. A launch delay alone had still left two windows inactive.

| Study | Checks on each client |
| --- | --- |
| [Split views and controls](wayland.json) | 73 frames, six split commits, four switch changes, ten slider edits, fourteen value callbacks and five date changes |
| [Nested scrolling](wayland-nested.json) | 28 samples including transfer at a child limit |
| [Menu](wayland-menu.json) | 36 frames, six actions, one outside dismissal and zero parent scrolls |
| [Navigation](wayland-navigation.json) | 22 samples and three commits |
| [Table](wayland-table.json) | 23 recorded states including contact cancellation and reordering |
| [Touch targets](wayland-targets.json) | 86 frames and sixteen changes |
| [Rows](wayland-rows.json) | 222 frames and 57 changes |
| [Editing](wayland-edit.json) | 256 steps with UTF-16 selections, marked text, edge scrolling, mixed direction and wrapping |

The first Wayland edit failed at step 63. A cursor rectangle update, commit and bare `zwp_text_input_v3.done` preceded the loss of the marked range. The [Wayland change](../../../patches/zed-linux-wayland-preedit-owner.patch) restricts cancellation to a composition owned by the protocol. This exposed another issue at step 229. Down across a shorter Hebrew row landed at 14 instead of 17. The editor now keeps the chosen cell edge in window coordinates. Moving down and back up yielded 5 → 8 → 17 → 8 → 5. AppKit matched all 54 shared selections. The other 202 steps are Linux extensions.

The original Debian reference still differs at 17 font-sensitive readings. Four clip-edge selections ended at 57 or 24 instead of 55 or 25. Thirteen soft-wrap readings put the break at 54 instead of 48. The [fixture](../../../ports/linux/examples/fixture_touch/edit/geometry.rs) checks the break against both rendered rows. The explicit Ubuntu comparison uses the offsets from the first successful paired run, then checks them exactly on the final build. All events, marked states and remaining selections must match the original. Wayland and XWayland must agree everywhere.

Follow the [guest instructions](../../../docs/integration.md#check-wayland-and-xwayland-on-ubuntu-arm64) to create new reports. To verify these captures offline, run the following in a checkout with the eight Linux references.

```sh
python3 scripts/check-ubuntu-touch.py evidence/interaction/ubuntu-arm --session --require-all --ubuntu-fonts
python3 -B -m unittest scripts.test_ubuntu_touch scripts.test_ubuntu_vulkan scripts.test_ubuntu_atspi
```

Earlier comparisons cover [switch settling](../switch/settle/linux/light/settle.json), [slider presentation](../slider/presentation/summary.json), [text fields](../fields/linux/light/results.json) and the [document editor](../quill/linux/results.json). Physical input, a real IME service, Orca speech, hardware Vulkan, fractional desktop scaling and end-to-end presentation remain open.

## Glass Studio

The [review app](../../../docs/integration.md#try-glass-studio) ran on macOS Metal and on the GNOME ARM64 guest with XWayland and software Vulkan. The same source at `f272aa72d` served both builds. The Ubuntu executable had SHA-256 `58dafbe16035e5510e745ad15a61982481893ff5f3d9eee9b89c77862031961e`. The following input replays ran separately from the live windows.

**Linux.** A full-window layer prevented accidental input to the controls but also blocked the original hover callback. With the pointer held, the lens stayed at (313, 259) through all three moves and jumped on release. Tracking movement during the window's capture phase fixed this. The [measurements](studio-linux.txt) use Xvfb with Openbox and headless Sway at 1×, both with the CPU Vulkan build.

To repeat the check in a fresh 980 × 640 client area, press at (314, 260). Wait for the expansion from 245 × 105 to 261 × 121. Move to each point below, keeping the button down and pausing 200 ms per sample. Release only after the third frame.

| Pointer | X11 lens center | Wayland lens center |
| --- | --- | --- |
| (258, 270) | (257.5, 268.5) | (257.5, 268.5) |
| (200, 300) | (199, 299) | (199, 299) |
| (140, 372) | (139, 371) | (139, 371) |
| Released | (139, 371) | (139, 371) |

Next click the photo at (420, 122). Drag over the strength slider (765, 262), picker (752, 168) and switch (900, 372). Release, then click the photo at (180, 345). The control region from (633, 60) to (945, 448), exclusive at the far edges, matched its initial pixels on both backends. To estimate lens centers, use the per-channel median of the initial, photo, returned, released-over-inspector and held-over-picker frames as a background. Count pixels differing by more than five levels in any channel. Take the midpoint of the outer columns with at least nine such pixels and outer rows with at least twelve.

**Mac.** A [hidden GPUI replay](studio-mac.txt) checked 18 steps with synthetic mouse input and a redraw between steps. It preserved a grip 55 pt left and 10 pt above center, clamped the lens at the bottom right and stopped tracking after a move with no button pressed. These checks cover position and input routing. Physical dragging, frame timing and SwiftUI optical comparisons remain open.

**Color capture.** During the first guest run the X11 client returned RGB (0, 122, 255) on the slider. UTM's screenshot export showed (0, 184, 255). A color-managed macOS capture of the visible VM window preserved the expected blue. Use the host capture or a client readback for color work on this setup.

### Repeatable lens checks

The [replay results](studio-replays.json) cover the default capsule over Black sand in a 980 × 640 window. The input fix landed in `b0cb3a03f` and the Mac replay in `83aeb11c3`.

**Mac.** On macOS 27.3.1, the [hidden Metal replay](../../../docs/agent-inspection.md#inspect-glass-studio) sent mouse events directly to GPUI with simulated activation at 2×. Only the drag across controls passed before the fix. The baseline used the same hidden window origin to avoid rounding the client height. All five cases now pass **422 checks across 36 frames**. Picking up the lens moves focus off Reset. Releasing and grabbing again before paint preserves the offset. The photo receives presses outside the capsule's curved edge, and losing the mouse button stops tracking even before the first paint. During drag reversal the painted lens grew from 245 × 105 pt to 261 × 121 pt at the 500 ms hold and returned to 245 × 105 pt after release.

Run from the development checkout on a Mac with transparency enabled.

```sh
python3 scripts/inspect-macos.py suite native/studio --capture frames
```

**Linux.** The [pointer replay](../../../ports/linux/glass_studio.py) used private Xvfb with Openbox and headless Sway, both at 1× with CPU Vulkan. On both displays the old lens stayed at (253, 176) when the pointer pressed the exposed photo at (366, 132). Both now reach (366, 132) and pass **16 positions each**. Image comparisons allow 2 px of center error. The inspector matched its original pixels after the drag and the switch still responded to two fresh clicks.

Use the [Linux test packages](../../../ports/linux/Dockerfile) as a regular user. The replay launches the app with the [software Vulkan restrictions](../../../docs/integration.md#ubuntu-arm64-in-utm). The last command rechecks saved PNGs and hashes offline with Pillow and NumPy.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu \
  --example glass_studio --example fixture_pointer --example fixture_keyboard
out=$(mktemp -d)
python3 ports/linux/glass_studio.py "$out" --examples target/ubuntu/debug/examples
python3 ports/linux/glass_studio.py "$out" --verify
```

**Desktop recordings.** A separate [River delta comparison](../../../docs/integration.md#try-glass-studio) used two scripted mouse drags per 980 × 640 window with 100% zoom and a clear circle at size 6. The recordings used AppKit on macOS 27.3.1 and GNOME XWayland with Mesa CPU Vulkan on the 1280 × 800 Ubuntu ARM64 guest in UTM 5.0.9. Neither slider showed a focus ring in any recorded frame. Physical input, frame pacing, hardware Vulkan and optical fidelity against SwiftUI remain unverified.
