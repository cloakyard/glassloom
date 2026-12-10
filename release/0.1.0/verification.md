# 0.1.0 candidate verification

The current [0.1.0 archives](SHA256SUMS) passed a locked workspace publish dry run with Rust 1.100.1. The Glassloom package contains the public guide URL, a crates.io quick start and the standalone slider as `examples/slider.rs`. Comparing the new archive with its predecessor showed changes only to the two manifest files, the README and the example. All 12 renderer archives kept their original hashes. All 13 names returned HTTP 404 from the crates.io sparse index on December 10, 2026. Publication and the first public Cargo install are pending.

The platform results below describe the earlier 0.1.0 rehearsal (Glassloom SHA-256 `a6ab6128af4f0bffbdc6b907c4d2c29eebe43d41592ceed668b6e9433b0fcb4c`).

| Check | Result |
| --- | --- |
| Packaging | Cargo packaged all 13 crates with the release lockfile. Its workspace publish dry run produced identical compressed archives. A second macOS build and an independent Ubuntu build reproduced all 13 hashes. [CI run](https://github.com/cloakyard/glassloom/actions/runs/48473455904) |
| Archive contents | Each crate contains version 0.1.0, its README and license. The library includes the MIT license, Apache-2.0 text and third-party notice. The 12 modified dependencies each include their Apache-2.0 license. |
| Registry names | The crates.io API returned HTTP 404 for all 13 names on December 10. Ownership and permission to publish must be confirmed at release. |
| macOS arm64, Metal | An external app installed from the candidate registry with Glassloom as its only direct dependency. All 16 public API tests passed. The focused slider reported the correct name, limits, five-point step, snapping and clamping through macOS Accessibility. |
| Linux arm64, Mesa llvmpipe | The same app selected the 12 Linux-side packages and passed all 16 API tests. The first Wayland light 2× capture showed a stale thumb position in the first frame of a rightward drag. The full replay passed the drag, recoil, input and accessibility assertions on X11 and Wayland at 1× and 2× in both appearances. All 56 resting images matched the source build. [Linux reports and first-frame trace](../../evidence/installation/0.1/candidate/linux). Hardware Vulkan and presentation latency remain open. |
| Windows Server 2022, native MSVC | The packaged app passed 16 API tests in each configuration. On the Microsoft Basic Render Driver at 96 DPI, 15,481 capsule pixels differed between D3D11 glass and the opaque fallback. Both windows preserved the interior on resize and restore. [Windows captures](../../evidence/installation/0.1/candidate/windows) |
| Windows cross-check | Cargo resolved the MSVC dependency graph and type-checked the GNU slider and API with the default features and with D3D11 glass enabled. Physical GPU scaling and timing remain open. |
| Showcase | The static Astro build and Cloudflare Workers deployment dry run passed. The configured hostname is `glassloom.cloakyard.com`. Production DNS and TLS resolved on December 10. At this check the Worker returned `Hello world` with HTTP 200 on every path. Verify public routes again after deploying the showcase. |

Cargo reported future-compatibility warnings for `block 0.1.6` and `proc-macro-error2 2.0.1`. The package tests above cover today's toolchain. The [component tracker](../../docs/components.md) records SwiftUI parity separately from these packaging results.
