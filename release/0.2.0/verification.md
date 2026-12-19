# Glassloom 0.2.0 verification

**Awaiting publication.** The seven [candidate jobs](https://github.com/cloakyard/glassloom/actions/runs/50471540159) test [8eff7298](https://github.com/cloakyard/glassloom/commit/8eff7298ce32c0885839e77ccd159dae99ac44d1). The [Ubuntu rebuild](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733522121) matched the reviewed [lockfile](Cargo.lock) and [13 checksums](SHA256SUMS). [Reproduce the checks](README.md#reproduce-the-release-checks).

## Desktop

Each source job builds the starter outside the checkout and generates rustdoc. Each packaged app declares one dependency, compiles both README examples, runs the consumer suites and checks the version, upgrade guide and slider and surface methods in the installed crate’s Rustdoc.

| Host | Source | Packaged app |
| --- | --- | --- |
| macOS | [Metal](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733522495) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733657996). AXSlider focus, increments, snapping and limits. |
| Linux | [wgpu](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733522395) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733658006). AT-SPI values and limits on software Vulkan. |
| Windows | [MSVC](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733522336) | [43 API checks per build](https://github.com/cloakyard/glassloom/actions/runs/50471540159/job/155733657990). Opaque and D3D11 captures on the Microsoft Basic Render Driver. |

For an offline reference, download `Glassloom-0.2.0-Rust-API` from the [candidate run](https://github.com/cloakyard/glassloom/actions/runs/50471540159) while the artifact is available. Extract the ZIP and open `glassloom/index.html`. This copy shows the Linux API. To keep a local copy for another desktop, set `GLASSLOOM_API_DIR` to a new absolute directory before the replay.

To replay locally, run `python3 scripts/check-registry host --archives target/glassloom-0.2.0/archives` in a graphical session with Accessibility access on macOS or AT-SPI on Linux. On Windows install [the Python dependencies](../../ports/windows/requirements.txt) and use `python scripts/check-registry windows --archives target/glassloom-0.2.0/archives`.

## Web refinements

In Chromium with SwiftShader, the [browser replay](../../evidence/web/consumer.json) matched a full repaint for 79 frames on each of WebGPU and WebGL 2. Moving a lens eight times over a stationary panel needed no new backdrop uploads after warm-up. [Check your device](https://glassloom.cloakyard.com/check-gpu/).

## Limits

Hosted graphics and simulated input leave physical display timing, scaling, touch and screen reader behavior open. Check the [platform evidence](../../docs/roadmap.md#platform-evidence) before drawing hardware conclusions. Review the macOS `block` dependency warning before changing toolchains.

Public registry downloads, live docs.rs pages and clean installs remain [post-publication checks](README.md#after-publication).
