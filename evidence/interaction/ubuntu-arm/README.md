# Ubuntu ARM64 on a GNOME desktop

Glassloom 0.3.0-dev.1, December 27, 2026. Ubuntu 26.10, kernel 7.3.0-23-generic aarch64, Mesa 26.2.4, GNOME Wayland with XWayland at 1×, 1280 × 800, system animations on. UTM 5.0.9 ran on an M2 Max with macOS 27.3.1. The pinned Linux ARM64 build container produced the development binaries. The guest ran the window and Vulkan probes. The 396 Rust tests passed in the container with the software flag both on and off.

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
