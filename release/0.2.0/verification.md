# Glassloom 0.2.0 verification

**Awaiting publication.** The seven [candidate jobs](https://github.com/cloakyard/glassloom/actions/runs/50472477615) test [85bfacc5](https://github.com/cloakyard/glassloom/commit/85bfacc5e6dfdb89dfcd8839c6000ac9628fb5b9). The [Ubuntu rebuild](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736468147) matched the reviewed [lockfile](Cargo.lock) and [13 checksums](SHA256SUMS). [Reproduce the checks](README.md#reproduce-the-release-checks).

## Desktop

Each source job builds the starter outside the checkout and generates rustdoc. Each packaged app declares one dependency, compiles both README examples and runs the consumer suites. The Rustdoc check verifies the installed version, upgrade guide, slider constructor and surface methods.

| Host | Source | Packaged app |
| --- | --- | --- |
| macOS | [Metal](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736468145) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736595544). AXSlider focus, increments, snapping and limits. |
| Linux | [wgpu](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736467884) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736595602). AT-SPI values and limits on software Vulkan. |
| Windows | [MSVC](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736468229) | [43 API checks per build](https://github.com/cloakyard/glassloom/actions/runs/50472477615/job/155736595524). Opaque and D3D11 captures on the Microsoft Basic Render Driver. |

For an offline reference, download `Glassloom-0.2.0-Rust-API` from the [candidate run](https://github.com/cloakyard/glassloom/actions/runs/50472477615) while the artifact is available. Extract the ZIP and open `glassloom/index.html`. This copy shows the Linux API. To keep a local copy for another desktop, set `GLASSLOOM_API_DIR` to a new absolute directory before the replay.

To replay locally, run `python3 scripts/check-registry host --archives target/glassloom-0.2.0/archives` in a graphical session with Accessibility access on macOS or AT-SPI on Linux. On Windows install [the Python dependencies](../../ports/windows/requirements.txt) and use `python scripts/check-registry windows --archives target/glassloom-0.2.0/archives`.

## Web refinements

In Chromium with SwiftShader, the [browser replay](../../evidence/web/consumer.json) matched a full repaint for 100 frames on each of WebGPU and WebGL 2. After warm-up, eight moves with artwork on both layers reduced image uploads from 24 to zero per renderer. [Check your device](https://glassloom.cloakyard.com/check-gpu/).

Both renderers restored the sampled glass pixels after a simulated touch cancellation or track resize. Neither edit committed. The next drag committed once. Chromium, Firefox and WebKit also rejected late releases after the slider’s panel was detached and reinserted.

The [Linux screen reader check](../../evidence/web/interaction-access.json) follows Sun and Lens on the same slider. In Chromium, Orca sometimes skips the repeated radio name when tabbing back to Lens. The check reads focus and selection through AT-SPI at that step and requires speech for both target changes and the slider values.

## Limits

Hosted graphics and simulated input leave physical display timing, scaling, touch and screen reader behavior open. Check the [platform evidence](../../docs/roadmap.md#platform-evidence) before drawing hardware conclusions. Review the macOS `block` dependency warning before changing toolchains.

Public registry downloads, live docs.rs pages and clean installs remain [post-publication checks](README.md#after-publication).
