## Standalone consumer checks

The [installer](../../../scripts/install) was exercised with Rust 1.100.1 on macOS and in the Linux test container. The [replay](../../../scripts/check-consumer) created each starter outside the checkout and moved it to a new location before its first build. Both builds reused Cargo caches. The Linux container mounted the starter independently of the repository. The Mac installation downloaded GPUI from crates.io. The Linux installation used a checksum-verified copy of the pinned Zed archive.

The [Mac](macos.txt) and [Linux](linux.txt) transcripts record the external API test and unique dependency paths. The Mac temporary path is abbreviated to `APP`. Both graph checks found one GPUI and one glass crate inside the application. Each renderer uses different GPUI sources. The Linux installation includes eleven Zed crates, counting the nested derive macro, and occupies about 11 MiB on the test host.

| Installed binary | Result |
| --- | --- |
| Mac app | The independent accessibility client matched [all six slider readings, focus, role and range](../../interaction/slider/macos/ax.json). |
| Linux app | On Mesa llvmpipe the complete [light](../../interaction/slider/linux/light/results.json) and [dark](../../interaction/slider/linux/dark/results.json) reports matched the archived files byte for byte. This covers X11 and Wayland at both scales, including reversal, cancellation and outside release. |

The library-only check used a second, empty `cargo new --vcs none clean-client` project on each system. It followed the [existing app instructions](../../../docs/integration.md#install-into-an-existing-app) without copying a lockfile, placed [the compatibility test](../../../crates/gpui-liquidglass/tests/api_0_1.rs) in `tests/`, and passed `cargo test --locked --test api_0_1` after Cargo resolved dependencies. A Linux offline attempt had only the withdrawn spin 0.10.0 in its cache. Online resolution selected 0.10.1. The Linux starter lockfile was updated and the installed app replayed again.

## SwiftUI reference

The following comparison uses the separate Mac probe with the same public slider, at 2× in Aqua. The installed app was tested through accessibility. The image comes from the [pointer fixture](../../../scripts/compare-pointer).

![SwiftUI and GPUI thumb positions from rest through release](slider/slider.png)

The [recorded errors](slider/slider.json) show a width difference of 0 pt at rest and release, and 1 pt during press, travel and hold. Run `./scripts/check-preview` to regrade these crops alongside the earlier baseline. The release milestone covers source installation and 0.1 compatibility. Public distribution and Windows rendering remain open.
