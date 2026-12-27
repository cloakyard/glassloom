# Standalone desktop apps in 0.3

On December 27, 2026, the [starter check](../../../../scripts/check-starters)
built 12 standalone apps on each of two ARM64 hosts. The app directory
moved before the first build. All apps shared a single vendored runtime
per host. Each had its own source tree and Cargo manifest. Only Glass
Studio, Lightbox and Fieldwork requested JPEG support. The library API
documentation built on both hosts. [Sizes and SHA-256 digests](builds.json)
identify the development executables used here. Different checkout paths
and toolchains may produce different hashes.

| Environment | What ran |
| --- | --- |
| M2 Max, macOS 27.3.1, Xcode 27.3, Rust 1.101.0 | 12 builds and 395 library tests. A visible exported Library passed [10 light appearance checkpoints](mac-library.json), including resize, rapid close, keyboard routing and a second profile edit. |
| Debian 13.8 ARM64, Rust 1.100.1, Docker, Mesa software Vulkan | 12 builds and 399 library tests. Isolated Xvfb and Sway sessions exercised the exported Glass Studio, Library and Lightbox apps. |
| Windows targets from macOS | Cargo metadata identified the expected executable in all 12 manifests. Both the default and D3D11 builds still require a Windows host. |

## What the replays check

- Glass Studio covered [20 grip positions](../../../linux/glass-studio-grip/README.md)
  and [13 River delta positions](../../../linux/glass-studio/README.md) per
  backend. The [measured bounds](studio.json) include executable and frame hashes.
- Library covered [10 rapid-close checkpoints](../../../interaction/library-settings-return/fast-close/README.md)
  and [13 form checkpoints](settings.json) at each of two scales and
  appearances per backend. The latter included toggling previews, selecting
  Large, holding the slider at 75%, committing 100% and checking the second window.
- Lightbox followed [39 states](lightbox.json) at each of two scales per
  backend, including panel keyboard navigation, dismissal, replacement,
  unavailable commands and returning to a menu.
- The [Mac inspector](../../../../docs/agent-inspection.md#inspect-an-installed-starter)
  separately loaded relocated Studio and Library sources. All 11 Studio
  scenarios passed 1,475 checks over 116 frames. All three Library scenarios
  passed 338 checks over 31 frames. Those scenes use the checkout's instrumented
  renderer. The [source watcher test](../../../../scripts/test_inspect_macos.py)
  also caught a changed default profile and a deleted file before recovering.

These are development binaries. The Linux run used local containers.
The results do not cover physical touch, screen reader speech, hardware
Vulkan, a new Ubuntu UTM session, or installed release packages. Only the
listed apps received live input. The [paired Mac comparison](../../../interaction/library-settings-return/fast-close/README.md#visible-swiftui-and-glassloom-windows)
uses a separate probe to set both appearances.

## Reproduce

Follow the [platform setup](../../../../docs/integration.md#try-glassloom-03)
and choose an unused output directory. From the repository root, run
`python3 scripts/check-starters --export-bins target/starter-apps`. To check
a different target's manifests, run
`python3 scripts/check-starters --metadata-only --platform windows`.

For desktop replay on Linux use the [test dependencies](../../../../ports/linux/Dockerfile)
and a regular user. Run the following from the repository root with a
local default Cargo target directory. The fixture helpers send input on
the isolated displays.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml \
  --example fixture_pointer --example fixture_keyboard
apps="$PWD/target/starter-apps"
cp ports/linux/target/debug/examples/fixture_pointer \
   ports/linux/target/debug/examples/fixture_keyboard "$apps/"
export GLASSLOOM_SOFTWARE_VULKAN=1
python3 ports/linux/glass_studio.py "$(mktemp -d)" --grip --examples "$apps"
python3 ports/linux/glass_studio.py "$(mktemp -d)" --river --examples "$apps"
for theme in light dark; do
  GLASS_APPEARANCE="$theme" ./scripts/compare-studio-linux --library-settings-fast-close "$apps"
  GLASS_APPEARANCE="$theme" ./scripts/compare-studio-linux --library-settings "$apps"
done
./scripts/compare-studio-linux --lightbox "$apps"
```
