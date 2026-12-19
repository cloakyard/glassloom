# Glassloom 0.2.0 verification

**Awaiting publication.** All seven jobs in the [candidate workflow](https://github.com/cloakyard/glassloom/actions/runs/50457659636) passed on [d3325472](https://github.com/cloakyard/glassloom/commit/d33254728db91e02196c753627417ca5f91e8462). The [Ubuntu rebuild](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689749171) matched the reviewed [lockfile](Cargo.lock) and [13 checksums](SHA256SUMS). [Reproduce the checks](README.md#reproduce-the-release-checks).

## Desktop

Each source job builds the starter outside the checkout and generates rustdoc. Each packaged app declares one dependency, compiles both README examples and runs the consumer suites.

| Host | Source | Packaged app |
| --- | --- | --- |
| macOS | [Metal](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689749371) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689878982). AXSlider focus, increments, snapping and limits. |
| Linux | [wgpu](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689749484) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689879035). AT-SPI values and limits on software Vulkan. |
| Windows | [MSVC](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689749376) | [43 API checks per build](https://github.com/cloakyard/glassloom/actions/runs/50457659636/job/155689879071). Opaque and D3D11 captures on the Microsoft Basic Render Driver. |

To replay locally, run `python3 scripts/check-registry host --archives target/glassloom-0.2.0/archives` in a graphical session with Accessibility access on macOS or AT-SPI on Linux. On Windows install [the Python dependencies](../../ports/windows/requirements.txt) and use `python scripts/check-registry windows --archives target/glassloom-0.2.0/archives`.

## Web refinements

The [browser replay](../../evidence/web/consumer.json) matched a full repaint for 67 frames on each of WebGPU and WebGL 2. Moving a lens eight times over a stationary panel needed no new backdrop uploads after warm-up. [Check your device](https://glassloom.cloakyard.com/check-gpu/).

## Limits

Hosted graphics and simulated input leave physical display timing, scaling, touch and screen reader behavior open. Check the [platform evidence](../../docs/roadmap.md#platform-evidence) before drawing hardware conclusions. Review the macOS `block` dependency warning before changing toolchains.

Public registry downloads, live docs.rs pages and clean installs remain [post-publication checks](README.md#after-publication).
