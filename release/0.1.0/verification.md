# Glassloom 0.1.0 verification

## Public release · December 10, 2026

Crates.io accepted the library and all 12 renderer dependencies at version 0.1.0. The release workspace was built from commit `45646293`. Each public index entry and downloaded archive matched the [reviewed SHA-256 manifest](SHA256SUMS). The library archive has SHA-256 `96b0803ecf1a7249ea76b249d6353bdba5c5a02d2410708999bd9145fa71ec88`. [Release source](https://github.com/cloakyard/glassloom/commit/45646293f05b9f3e2e9dc4e56b0a31e4c2622846) · [Published library](https://crates.io/crates/glassloom/0.1.0)

The public install checks created a new app, Cargo home and build directory outside the checkout. Each app installed Glassloom as its only direct dependency. The slider shipped in `examples/slider.rs` matched the [download in the install guide](https://glassloom.cloakyard.com/source/registry-slider.rs.txt).

| Public install | Result |
| --- | --- |
| macOS 27.2.1, Apple M2 Max, Metal | All 16 API tests passed. The focused slider reported its name and 0–100 range. Accessibility incremented 50 to 55, decremented to 50, snapped 73 to 75 and clamped out-of-range values at both ends. |
| Linux arm64, X11, Mesa 25.0.7 llvmpipe Vulkan | All 16 API tests passed. AT-SPI reported a 0–100 range with five-point steps, read the initial 50 and confirmed that setting 73 snapped to 75. |
| Windows Server 2022, MSVC, Microsoft Basic Render Driver at 96 DPI | All 16 API tests passed in each of the default opaque and opt-in D3D11 configurations. UI Automation read 50, setting 73 snapped to 75, and Right advanced the focused slider to 80. Both surface windows survived resize and restore. Glass differed from opaque in 15,481 capsule pixels. |

Ubuntu independently verified all 13 public archives in the [public install workflow](https://github.com/cloakyard/glassloom/actions/runs/48524998803). Physical Linux and Windows GPU comparisons and frame timing remain open for 0.1.x.

The published Rustdoc served the crate index and the `GlassSurface` and `GlassSlider` reference pages. [Versioned Rust API](https://docs.rs/glassloom/0.1.0/glassloom/)

The production film matched the reviewed MP4 byte for byte. Chromium, Firefox and WebKit played it, sought to the zoom demonstration and displayed the corresponding caption. The searchable install guide passed keyboard, mobile and JavaScript-disabled navigation checks in the same engines. [Film](https://glassloom.cloakyard.com/showcase/preview/) · [Install guide](https://glassloom.cloakyard.com/docs/install-from-cratesio/)

## Candidate archive review

The candidate [0.1.0 archives](SHA256SUMS) passed a locked workspace publish dry run with Rust 1.100.1. The Glassloom package contains the public guide URL, a crates.io quick start and the standalone slider as `examples/slider.rs`. Comparing the new archive with its predecessor showed changes only to the two manifest files, the README and the example. All 12 renderer archives kept their original hashes. All 13 names returned HTTP 404 from the crates.io sparse index on December 10, 2026. This check took place before the first upload.

The refreshed candidate passed all 16 external API tests in each of four configurations covering macOS Metal, Linux wgpu, Windows default and Windows with `windows-glass`. Each app had Glassloom as its sole direct dependency. macOS passed the slider accessibility replay. The Linux X11 and Wayland replay matched all 56 resting images at 1× and 2× across both appearances. Ubuntu independently reproduced every archive checksum, and the native Windows runner checked surface resize and restore. [Candidate build and Windows tests](https://github.com/cloakyard/glassloom/actions/runs/48483448418)

## Candidate from main

On December 10, 2026, macOS and Ubuntu independently rebuilt all 13 archives from `c0a1b3ba`. The downloaded CI artifact matched every reviewed SHA-256. Glassloom itself has SHA-256 `96b0803ecf1a7249ea76b249d6353bdba5c5a02d2410708999bd9145fa71ec88`. A locked Linux Rustdoc build from the staged workspace produced the library index and the `GlassSlider` reference. [Merge commit](https://github.com/cloakyard/glassloom/commit/c0a1b3baf493790d6b9a65350af8a757b5c481cd) · [Candidate workflow and artifacts](https://github.com/cloakyard/glassloom/actions/runs/48485338872)

An isolated Cargo publish dry run from the retained workspace reproduced all 13 archive hashes. Windows MSVC passed all 16 external API tests in both the default configuration and with `windows-glass`. The glass and opaque captures differed in 15,481 capsule pixels. Physical Windows and Linux GPU checks remain open.

The production docs passed keyboard search, mobile navigation and JavaScript-disabled navigation in Chromium, Firefox and WebKit. Each browser loaded the light and dark slab marks on the showcase and docs. The live social card, favicon, both logo images and downloadable slider matched the files in the merge commit byte for byte. [Production install guide](https://glassloom.cloakyard.com/docs/install-from-cratesio/)

## Recheck after the window focus changes

The release workspace at `61a1138e` reproduced all 13 reviewed archive hashes on macOS and Ubuntu. A fresh install of the reviewed packages passed the 16 external API tests on macOS Metal and Linux llvmpipe. The Mac accessibility client verified slider limits, snapping and clamping. X11 and Wayland passed the packaged slider replay at 1× and 2× in both appearances. Windows MSVC passed the 16 API tests with default features and again with D3D11 glass enabled, including a separate window resize and restore check. [CI archive and Windows results](https://github.com/cloakyard/glassloom/actions/runs/48490105561)

On December 10 the public index returned HTTP 404 for all 13 names. At that point, physical Vulkan and Windows GPU checks, maintainer publishing access and first public installation on each platform were open.

## First-publication preflight

On December 10, macOS rebuilt the candidate from `e3afa25a`. The locked workspace publish dry run reproduced all thirteen reviewed archives. A separate single-package dry run for `glassloom-gpui-desktop` reproduced the same bytes from the retained workspace. The public sparse index returned 404 for each of the thirteen names. The signed-in crates.io account showed a verified maintainer email. The maintainer configured Cargo login in the default Cargo home used by Homebrew. With Homebrew Cargo and rustc 1.100.1, a locked workspace publish dry run reproduced all 13 reviewed archives. The dry run checks packaging. The registry evaluates first-publication permissions when an upload is submitted.

The fresh macOS and Linux consumers each passed all sixteen API tests. The Mac slider passed its accessibility replay. Linux matched all 56 resting images across both appearances on X11 and Wayland at 1× and 2×. Ubuntu reproduced the release hashes independently. The Windows MSVC job passed the same sixteen tests with default features and with D3D11 glass. It recorded 15,481 changed capsule pixels between glass and opaque and preserved the surface on resize and restore. The Linux and Windows adapters were software renderers. [Ubuntu package and Windows run](https://github.com/cloakyard/glassloom/actions/runs/48498999222)

The [publish runbook](README.md#publish-and-verify-the-public-install) includes the new-crate rate limit and a read-only public-archive check for resuming the first upload. The first public Cargo install on each platform follows publication.

## Earlier rehearsal

The platform results below describe the earlier 0.1.0 rehearsal (Glassloom SHA-256 `a6ab6128af4f0bffbdc6b907c4d2c29eebe43d41592ceed668b6e9433b0fcb4c`).

| Check | Result |
| --- | --- |
| Packaging | Cargo packaged all 13 crates with the release lockfile. Its workspace publish dry run produced identical compressed archives. A second macOS build and an independent Ubuntu build reproduced all 13 hashes. [CI run](https://github.com/cloakyard/glassloom/actions/runs/48473455904) |
| Archive contents | Each crate contains version 0.1.0, its README and license. The library includes the MIT license, Apache-2.0 text and third-party notice. The 12 modified dependencies each include their Apache-2.0 license. |
| Registry names | The crates.io API returned HTTP 404 for all 13 names on December 10. Ownership and permission to publish must be confirmed at release. |
| macOS arm64, Metal | An external app installed from the candidate registry with Glassloom as its only direct dependency. All 16 public API tests passed. The focused slider reported the correct name, limits, five-point step, snapping and clamping through macOS Accessibility. |
| Linux arm64, Mesa llvmpipe | The same app selected the 12 Linux-side packages and passed all 16 API tests. The first Wayland light 2× capture showed a stale thumb position in the first frame of a rightward drag. The full replay passed the drag, recoil, input and accessibility assertions on X11 and Wayland at 1× and 2× in both appearances. All 56 resting images matched the source build. [Linux reports and first-frame trace](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/0.1/candidate/linux). Hardware Vulkan and presentation latency remain open. |
| Windows Server 2022, native MSVC | The packaged app passed 16 API tests in each configuration. On the Microsoft Basic Render Driver at 96 DPI, 15,481 capsule pixels differed between D3D11 glass and the opaque fallback. Both windows preserved the interior on resize and restore. [Windows captures](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/installation/0.1/candidate/windows) |
| Windows cross-check | Cargo resolved the MSVC dependency graph and type-checked the GNU slider and API with the default features and with D3D11 glass enabled. Physical GPU scaling and timing remain open. |
| Showcase | The static Astro build and Cloudflare Workers deployment dry run passed. The configured hostname is `glassloom.cloakyard.com`. Production DNS and TLS resolved on December 10. At this check the Worker returned `Hello world` with HTTP 200 on every path. Verify public routes again after deploying the showcase. |

Cargo reported future-compatibility warnings for `block 0.1.6` and `proc-macro-error2 2.0.1`. The package tests above cover today's toolchain. The [component tracker](../../docs/components.md) records SwiftUI parity separately from these packaging results.
