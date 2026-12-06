## Standalone consumer checks

The [installer](../../../scripts/install) was exercised with Rust 1.100.1 on macOS and in the Linux test container. The [replay](../../../scripts/check-consumer) created each starter outside the checkout and moved it to a new location before its first build. Both builds reused Cargo caches. The Linux container mounted the starter independently of the repository. Both installations used cached, checksum-verified archives of GPUI and the pinned Zed source.

The [Mac](macos.txt) and [Linux](linux.txt) transcripts record the external API test and unique dependency paths. The Mac temporary path is abbreviated to `APP`. Both graph checks found one GPUI and one Glassloom crate inside the application. Each renderer uses different GPUI sources. The Linux installation includes eleven Zed crates, counting the nested derive macro, and occupies about 11 MiB on the test host.

| Installed binary | Result |
| --- | --- |
| Mac app | The independent accessibility client matched [all six slider readings, focus, role and range](../../interaction/slider/macos/ax.json). |
| Linux app | The installed Glassloom starter passed the [light](linux-light.json) and [dark](linux-dark.json) slider checks on Mesa llvmpipe under X11 and Wayland at 1× and 2×. Values and actions matched the [original light](../../interaction/slider/linux/light/results.json) and [dark](../../interaction/slider/linux/dark/results.json) runs. Capture intervals and some intermediate thumb widths varied. |

The library-only check used an empty Rust package on each system. It followed the [existing app instructions](../../../docs/integration.md#install-into-an-existing-app) with the cached dependencies, copied [the compatibility test](../../../crates/glassloom/tests/api_0_1.rs) into `tests/`, and passed `cargo test --offline --test api_0_1` without a preexisting lockfile.

## SwiftUI reference

The following comparison uses the separate Mac probe with the same public slider, at 2× in Aqua. The installed app was tested through accessibility. The image comes from the [pointer fixture](../../../scripts/compare-pointer).

![SwiftUI and GPUI thumb positions from rest through release](slider/slider.png)

The [recorded errors](slider/slider.json) show a width difference of 0 pt at rest and release, and 1 pt during press, travel and hold. Run `./scripts/check-preview` to regrade these crops alongside the earlier baseline. The release milestone covers source installation and 0.1 compatibility. Public distribution and Windows rendering remain open.
