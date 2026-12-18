# 0.2.0 candidate verification

The [release rehearsal](https://github.com/cloakyard/glassloom/actions/runs/50290579071) passed for [4db8f4c8](https://github.com/cloakyard/glassloom/commit/4db8f4c86155ade5926b81cea7a6d307441dfff6) on macOS, Linux and Windows. Each app installed from the candidate registry. Publication and clean public installs remain open.

## Archive identity

Rust 1.100.1 packaged Glassloom and 12 renderer dependencies using the [reviewed lockfile](Cargo.lock). Cargo’s workspace publish dry run produced identical bytes. An independent Ubuntu rebuild matched all [13 SHA-256 checksums](SHA256SUMS). Each consumer checked the transferred archives, added only `glassloom` as a direct dependency and resolved the renderer for its host.

The [crates.io README](../../crates/glassloom/README.md) and package metadata changed the main archive. The other 12 checksums match the [previous candidate](https://github.com/cloakyard/glassloom/blob/8379307838f24245ae8420154eaf332b5ed7fc8e/release/0.2.0/SHA256SUMS). The poster links to a pinned source revision and adds no media files to the Rust package.

## Packaged apps

All three hosts ran the toolbar example from the installed README as a Rustdoc test. They built their windows from the installed `examples/slider.rs`. The API counts below exclude the README test.

| Runner | Selected packages | Original API | Additional API | Window and input checks |
| --- | ---: | ---: | ---: | --- |
| [macOS 26 arm64](https://github.com/cloakyard/glassloom/actions/runs/50290579071/job/155119686534) | 2 | 16 passed | 28 passed | The running AXSlider matched the [reference](../../evidence/interaction/slider/macos/ax.json). It took focus, stepped from 50 to 55 and back, snapped 73 to 75 and clamped −5 and 110 to 0 and 100. |
| [Ubuntu 24.04 x86-64](https://github.com/cloakyard/glassloom/actions/runs/50290579071/job/155119686472) | 12 | 16 passed | 28 passed | Xvfb and AT-SPI reported a 0–100 slider in steps of 5. The initial value was 50. Writing 73, 2, 98 and 49 returned 75, 0, 100 and 50. |
| [Windows Server 2022 MSVC](https://github.com/cloakyard/glassloom/actions/runs/50290579071/job/155119686407) | 2 | 16 passed per build | 27 passed per build | Opaque and D3D11 builds both ran the slider and surface checks. One file operation test is Unix-only. |

On Windows the two samples behind Clear measured RGB (134, 209, 199) and (255, 204, 155). Opaque returned (229, 233, 235) at both locations. Switching on glass changed 15,481 capsule pixels. Both variants preserved the sampled region through resize and restoration at 96 DPI. This verifies the feature switch. It gives no estimate of physical GPU timing or error against SwiftUI.

## Browser prototype

The browser build ships separately. The [native comparison and optical replay](https://github.com/cloakyard/glassloom/actions/runs/50285566372) check 2,592 Rust and JavaScript parameter combinations and 24 registered frames per browser renderer. The [workbench](../../ports/web/README.md#measure-a-saved-profile) also checks 18 selectable scenes per renderer, including Frosted and inactive windows. All 18 [offline demos](../../site/scripts/test-offline.mjs) passed on Chromium with WebGL 2 on SwiftShader and on Firefox and WebKit with opaque rendering. Hardware and mobile browser behavior still require device checks.

## Follow-up

- Address Cargo’s future-compatibility warning for `block 0.1.6` on macOS before changing the supported Rust toolchain.
- Track optical and hardware validation in the [roadmap](../../docs/roadmap.md#release-milestones).
- After publication, match public index entries and downloads against the reviewed checksums. Record the [public installs](README.md#before-announcing) separately.
