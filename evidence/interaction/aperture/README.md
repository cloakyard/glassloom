# Aperture on Glassloom 0.3

The [shared selector audit](../refresh/README.md) and [simulator replay](../refresh/mobile.md) cover the newer build. The desktop guest runs and browser captures below predate that change.

[Run Aperture](../../../docs/aperture.md) and start on Whitewater with Clear and Circle selected. The previews below are reduced WebP copies for visual review. The measurements use the original captures or live bounds.

![Aperture on macOS with the clear lens across the surf](mac.webp)

## Installation on macOS

On December 28, 2026, `python3 scripts/check-starters` built all 14 standalone apps on Apple silicon. The [local registry rehearsal](../../../docs/integration.md#check-the-development-packages-on-mac) then packaged 13 crates at `0.3.0-dev.1` and compared their bytes with a publication dry run. The main crate had SHA-256 `a535626121d7a2250ae737ad600382f905439576b0e03d8d8dee760d4e592782`. No packages were published.

The separate consumer built all 14 examples from the installed archive, including Aperture. Four documentation tests and 51 external API tests passed (16 for 0.1, 28 for 0.2 and 7 for development). The slider matched the [Mac accessibility reference](../slider/macos/ax.json). These results cover installation on macOS. The guest runs below use standalone binaries.

## Desktop checks

| System and input | Result |
| --- | --- |
| [macOS 27.3.1](mac.webp), M2 Max, Metal, 2×, simulated GPUI pointer and keys | [Nine checkpoints](mac.txt) cover [Spectrum with grid and settings](settings.webp), a material and shape change, reset, a held drag, cancellation, playback, pause and Shift+Arrow. The recorded coordinates are fractions of the content area. |
| [Windows 11 26H2 ARM64](windows.webp), UTM 5, VirtIO GPU 3D, D3D11, 96 dpi, injected Win32 mouse, keyboard and touch | [35 states followed by 18 on the revised build](windows.json). Escape and cancelled touch restored the original pixels. Checked the three scenes, materials and shapes, lens controls, play and pause, and restoration after resizing to 830 × 568. The subsequent startup focus change targets macOS. |
| [Debian ARM64](linux.webp), software Vulkan, synthetic pointer and keys | The same binary ran on [Openbox with X11](x11.json) and [Sway with Wayland](wayland.json). Each run captured 19 states with 14 visual transitions including grip, reversal, release and playback. The paused frames matched exactly. Resizing to 760 × 520, restoring 1120 × 740 and resetting reproduced the earlier reset frame. |

Windows change counts use a maximum channel difference greater than six. The second run reports the full frame, lens area, settings area and toolbar in that order. Each Linux frame lists its size, capture SHA-256 and RGB standard deviation. These checks detect a stuck renderer or failed restoration. They do not establish visual parity across platforms.

## Ubuntu ARM64 in UTM

On December 28, 2026, we ran the ARM64 executable on the [Ubuntu 26.10 GNOME desktop](../ubuntu-arm/README.md) in UTM with Mesa lavapipe. These are observations from the live guest using the UTM pointer and keyboard. The automated X11 and Wayland reports above come from separate Debian runs.

- **Wayland at 1×.** Dragging across the surf moved the crosshair to the release point. We selected Spectrum, enabled the grid, changed the circle to a tile and dragged the size slider from 270 to 355 pt. Turning refraction off straightened the grid through the tile. Escape and Reset restored the clear Whitewater circle.
- **XWayland at 1.25×.** We set the GPUI scale for one process and left GNOME at 1×. At the same console zoom, the 270 pt circle spanned about 675 image pixels, up from 540. A drag from (1443, 831) to (853, 650) in the 2560 × 1680 console image placed the crosshair at the endpoint. The Blue hour grid bent at the rim. Lens settings opened under its button and still read 270 pt.

To repeat after [building the Linux example](../../../docs/aperture.md#linux), run each command separately from the checkout in GNOME. Close the first window before starting the second.

```sh
./scripts/ubuntu-software-vulkan ./target/ubuntu/debug/examples/aperture
env -u WAYLAND_DISPLAY GPUI_X11_SCALE_FACTOR=1.25 ./scripts/ubuntu-software-vulkan ./target/ubuntu/debug/examples/aperture
```

The tested executable had SHA-256 `79f47fa67a275aa5e54c3149852c530725cdaa642b63195b8a0ea85ba5b816d4`. The scale check exercises client layout and input mapping. Physical display changes, GPU performance and direct touchscreen input were outside this run.

## Web and mobile

The [standalone file](web.webp) ran offline in Chromium and WebKit on macOS. Chromium covered WebGL 2 with mouse, keyboard and emulated touch, reduced motion and opaque touch fallback. The touch replay cancelled a held drag and gripped again during release. WebKit covered WebGL 2 touch taps and layout. The tests include a pixel comparison between Clear and Frosted and check toolbar hit targets down to 320 CSS pixels wide.

Safari rendered the WebGL 2 site in the [iPhone 18 Pro simulator](iphone.webp) and [iPad Pro 11-inch M5 simulator](ipad.webp) on iOS and iPadOS 27.3. These are launch frames taken before the short-window caption adjustment. No native mobile app or physical input was tested.

After installing the [agent prerequisites](../../../docs/agent-inspection.md#first-replay), run the offline tests and replay a gesture at phone width.

```sh
npm --prefix site run test:aperture
mkdir -p target/inspect
node site/scripts/inspect.mjs drive app/aperture --renderer webgl --viewport 390x844 --scale 1 \
  < evidence/interaction/aperture/gesture.jsonl > target/inspect/aperture.jsonl
```

The [replay](gesture.jsonl) selects Spectrum, presses and reverses the lens, releases, changes shape, captures a frame and checks the settings controls. Use `webgpu` or `opaque` to repeat the same input. The [three reports](web.json) show 104 tree nodes and about 16.3 CSS pixels of pickup expansion. The circle and tile have the same outer bounds, so inspect the snapshot for the corner change. Opaque mode checks interaction only.

The traces measure browser geometry. They do not measure display latency, GPU throughput, physical touch, screen reader behavior or motion agreement with a matched SwiftUI recording. These remain open comparisons.
