# Glassloom 0.2.0 verification

**Awaiting publication.** The seven [candidate jobs](https://github.com/cloakyard/glassloom/actions/runs/50481147042) test [097120f2](https://github.com/cloakyard/glassloom/commit/097120f2c31a31143eb447640b1c17380a01136c). The [Ubuntu rebuild](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763267853) matched the reviewed [lockfile](Cargo.lock) and [13 checksums](SHA256SUMS). [Reproduce the checks](README.md#reproduce-the-release-checks).

The full Cargo publishing dry run matched all 13 checksums. In an isolated offline cache, staging each prefix of the upload order and repackaging the remaining crates reproduced the expected checksums at all 12 interruption points. Registry permissions and live indexing still need confirmation.

## Desktop

Each source job builds the starter outside the checkout and generates rustdoc. Each packaged app declares one dependency, compiles both README examples and runs the consumer suites. The Rustdoc check verifies the installed version, upgrade guide, slider constructor and surface methods.

| Host | Source | Packaged app |
| --- | --- | --- |
| macOS | [Metal](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763267522) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763423487). AXSlider focus, increments, snapping and limits. |
| Linux | [wgpu](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763267748) | [44 API checks](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763423476). AT-SPI values and limits on software Vulkan. |
| Windows | [MSVC](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763267725) | [43 API checks per build](https://github.com/cloakyard/glassloom/actions/runs/50481147042/job/155763423491). Opaque and D3D11 captures on the Microsoft Basic Render Driver. |

For an offline reference, download `Glassloom-0.2.0-Rust-API` from the [candidate run](https://github.com/cloakyard/glassloom/actions/runs/50481147042) while the artifact is available. Extract the ZIP and open `glassloom/index.html`. This copy shows the Linux API. To keep a local copy for another desktop, set `GLASSLOOM_API_DIR` to a new absolute directory before the replay.

To replay locally, run `python3 scripts/check-registry host --archives target/glassloom-0.2.0/archives` in a graphical session with Accessibility access on macOS or AT-SPI on Linux. On Windows install [the Python dependencies](../../ports/windows/requirements.txt) and use `python scripts/check-registry windows --archives target/glassloom-0.2.0/archives`.

For a D3D11 hardware run, repeat at each Windows display scale and run `python ports/windows/verify-surface.py target/registry-windows-surface --require-hardware` after each capture. Save the output directory between runs. The check rejects known software adapters and checks the capsule bounds before, during and after resize. The hosted driver passes the pixel check only.

At [125%, 150% and 175%](../../docs/integration.md#check-fractional-scales-on-linux), X11 and Wayland matched pixel for pixel in 72 light and 78 dark pairs on Mesa 25.0.7 software Vulkan. This includes overlapping lenses, clipping, resize and focus restoration. The dark run also switched back to light.

On the M2 Max, all 32 recorded Metal cases had zero idle submissions and missed the latency budget. [Compare standard and confirmed redraws](../../docs/integration.md#compare-presentation-policies) with fresh recordings on the same Mac.

## Web refinements

In Chromium with SwiftShader, the [browser replay](../../evidence/web/consumer.json) matched a full repaint for 108 frames on each of WebGPU and WebGL 2. With two keyed foregrounds, eight moves reduced image uploads from 24 to zero after warm-up. Eight backdrop resizes reduced uploads from 24 to eight. [Check your device](https://glassloom.cloakyard.com/check-gpu/).

The [resource check](../../site/scripts/check-backdrop-reuse.mjs) tracked buffers and textures on both renderers, plus WebGL programs and framebuffers. All tracked handles were released at teardown. In [Chromium’s collection test](../../site/scripts/test-collection-consumer.mjs), obsolete rows became collectible while the app kept the controllers. These checks do not measure GPU driver memory.

After simulated loss of the backdrop canvas, [both renderers](../../site/scripts/check-backdrop-reuse.mjs) paused draws and uploads. The first frame after recovery matched a full repaint. Cancelling a touch or resizing a slider restored its original pixels. The next drag committed once.

In Chromium, Firefox and WebKit, [interrupted swipes](../../site/scripts/test-contact-consumer.mjs) left the message in place. Resizing an open action preserved focus. Escape cancelled a pull to refresh. Closing a sheet from a native form triggered one dismissal.

The [Linux screen reader check](../../evidence/web/interaction-access.json) follows Sun and Lens on the same slider. In Chromium, Orca sometimes skips the repeated radio name when tabbing back to Lens. The check reads focus and selection through AT-SPI at that step and requires speech for both target changes and the slider values.

## Limits

Hosted graphics and simulated input leave physical display timing, scaling, touch and screen reader behavior open. Check the [platform evidence](../../docs/roadmap.md#platform-evidence) before drawing hardware conclusions. Review the macOS `block` dependency warning before changing toolchains.

The desktop renderer’s optional `test-support` feature pulls in `git2` 0.20.4 through `gpui_util` 0.2.2. RustSec flags [remote listing](https://rustsec.org/advisories/RUSTSEC-2026-0183.html) and [blame signatures](https://rustsec.org/advisories/RUSTSEC-2026-0184.html). The helper only initializes a repository. The packaged `glassloom` lockfile excludes `git2` and `libgit2-sys`, including with `windows-glass`. Recheck when upgrading GPUI to a version that supports `git2` 0.21 or newer.

Public registry downloads, live docs.rs pages and clean installs remain [post-publication checks](README.md#after-publication).
