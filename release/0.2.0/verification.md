# 0.2.0 candidate verification

## Current candidate

The [current rehearsal](https://github.com/cloakyard/glassloom/actions/runs/50359511424) passed on [b680a008](https://github.com/cloakyard/glassloom/commit/b680a008388e7fac7ebbdef035789bce6e6528de). The [independent Ubuntu rebuild](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155357590143) matched all [13 checksums](SHA256SUMS). Only `glassloom` and `glassloom-gpui-desktop` changed from the [previous manifest](https://github.com/cloakyard/glassloom/blob/9e46def8/release/0.2.0/SHA256SUMS). The release lockfile and other 11 archives are unchanged. Publication remains on hold.

The clean source starter built on [macOS](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155357590561), [Linux](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155357590557) and [Windows](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155357590443). Each packaged app declared one direct dependency. Its renderer came from the candidate registry.

| Packaged app | API tests | Live check |
| --- | --- | --- |
| [Apple silicon Mac](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155371901455) | 16 original and 28 additional | The focused AXSlider stepped from 50 to 55 and back. Setting 73 produced 75. Out-of-range writes clamped to 0 and 100. |
| [Linux](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155357893089) | 16 original and 28 additional | AT-SPI reported the 0–100 range, step 5, rounding to 75 and both limits. |
| [Windows](https://github.com/cloakyard/glassloom/actions/runs/50359511424/job/155357893023) | 16 original and 27 additional per build | The opaque and D3D11 apps passed. Turning glass on changed 15,481 capsule pixels in the 370 × 180 capture. |

The first Mac consumer job could not acquire a hosted runner. Its retry used the same package artifact. The [separate Windows integration job](https://github.com/cloakyard/glassloom/actions/runs/50359511427/job/155357590455) passed 250 Rust tests across four suites. The [SwiftUI comparison](https://github.com/cloakyard/glassloom/actions/runs/50359511427/job/155376798397) verified eight keyboard checkpoints, both window returns and 20 sidebar states. The form still showed up to 9.5 pt of text edge error and a 5 pt switch offset. The earlier records below cover different hashes.

A second local dry run used the retained candidate workspace and matched all 13 pending archives. The registry still serves 0.1.0. No 0.2 packages were uploaded.

The [Metal job](https://github.com/cloakyard/glassloom/actions/runs/50357155252/job/155349407601) exercised [confirmed redraws](../../docs/research.md#presentation-confirmation-per-scene) on the virtual Apple device. The later change to the switch restored the [SwiftUI mouse release behavior](../../docs/research.md#switch-release-and-interruption). A Linux X11 replay confirmed a rightward drag still committed when Escape was pressed before release. The touch cancellation path remains distinct. A separate [42-checkpoint X11 replay](../../evidence/interaction/switch/turns-x11/README.md) passed the existing pixel, timing and AT-SPI checks at 1× on llvmpipe.

The [AppKit replay](https://github.com/cloakyard/glassloom/actions/runs/50359511501/job/155357590423) checked 23 switch frames and three callbacks with simulated contacts. The [Mac Settings replay](https://github.com/cloakyard/glassloom/actions/runs/50359511485/job/155357591149) checked 42 availability states and 30 focus moves, including two commits and both cancellations.

The [standalone browser comparison](../../evidence/web/consumer.json) covers host replacement on tap and drag release. A fixed 100 CSS pixel canvas tracked four simulated scale changes at 125, 200, 300 and 100 backing pixels. The [Orca check](../../evidence/web/interaction-access.json) recorded the Sun position slider, 51 and 50 after Right and Left, and on and off for the Frosted switch in three Linux browsers. It covers generated speech with opaque controls. Use [the device procedure](../../docs/integration.md#test-on-a-phone-or-another-computer) to check a physical display and assistive input.

### Web refinements

The [browser workflow](https://github.com/cloakyard/glassloom/actions/runs/50440963070) passed the portable build, Rust parameter comparison and optical replay at [2b84bfef](https://github.com/cloakyard/glassloom/commit/2b84bfef4c49288cbda7d14783bb2adc598a4bd3). The browser module ships separately. These changes leave the 13 Rust archives unchanged.

- **Static artwork.** In the [standalone replay](../../evidence/web/consumer.json), the [keyed backdrop](../../ports/web/README.md#reuse-an-unchanged-backdrop) matched fresh repaints in 67 frames each on WebGPU and WebGL 2. After warming the Frosted filter, eight finish changes reused the same artwork with zero new background uploads. WebGL 2 restored 56,544 pixels inside the working texture. Restoring the entire 393 × 157 px texture eight times would touch 493,608 pixels. This comparison excludes final presentation and measures work on SwiftShader. Physical frame timing remains open.
- **Moving lens.** The [overlap replay](../../ports/web/README.md#move-a-lens-over-a-stationary-panel) moved one control over a stationary panel and varied its strength. After warm-up, eight moves took eight draw calls and zero artwork uploads per renderer. Fresh repaints took 61 WebGPU draw calls including filtering, or 16 WebGL 2 draw calls excluding mipmap generation. Those counts describe separate rendering paths on SwiftShader. The [device check](https://glassloom.cloakyard.com/showcase/interaction/) measures the sun and lens motions separately.
- **Layer order.** With a Frosted panel over four Regular controls, WebGPU render passes fell from 18 to 9. When the panel covered only the first pair, both renderers copied four rectangles instead of five. The [replay](../../site/scripts/capture-web-glass.mjs) matched a fresh draw per layer for the three toolbar cases and all 81 four-layer material orderings on each backend. These are SwiftShader command counts. The older Metal reference still differs by 7.6/255 inside the dark increased-contrast Regular steps.
- **Vertical fader.** The [standalone slider checks](../../site/scripts/test-touch-consumer.mjs) exercise both vertical writing modes, thumb grip, a form reset and a change of layout during the final input. Chromium, Firefox and WebKit retain the native Up and Down increments. A Chromium emulated touch drag reached 100% with one commit. The software WebGPU replay compares a strip of the glass away from the controls at Clear and Frosted. This checks that the material changes. Physical touch, pen and display measurements remain open.
- **Touch and recovery.** The [standalone replay](../../evidence/web/consumer.json) checked cancellation, blur, removal and teardown during the final slider input in Chromium, Firefox and WebKit. Chromium released a pending device when the panel collapsed. After the panel reopened, a keyboard edit survived forced colors and the delayed pipeline completion.
- **Device checks.** The [GPU check](https://glassloom.cloakyard.com/check-gpu/) and the standalone file use the same test code. With both adapter requests returning null, Chromium linked the WebGL 2 translation and read back blurred stripes inside a Regular lens. Failed linking and empty readback were detected. All 19 [offline demos](../../site/scripts/test-offline.mjs) passed with WebGL 2 in Chromium and opaque controls in Firefox and WebKit. The [motion comparison](https://glassloom.cloakyard.com/showcase/interaction/) separates Clear and Frosted draw intervals from opaque runs. Hardware, mobile browser and display timing checks remain open.

## Earlier candidate rehearsals

The [release rehearsal](https://github.com/cloakyard/glassloom/actions/runs/50312040078) passed for the archives from [91ac8d9e](https://github.com/cloakyard/glassloom/commit/91ac8d9e15e9eb8dad5e7469d6a9f6087d0baf28). macOS, Linux and Windows installed them from the candidate registry. Publication and clean public installs remain open.

### Source install audit

The [December 18 rehearsal](https://github.com/cloakyard/glassloom/actions/runs/50345034568) rebuilt all 13 reviewed packages and passed the packaged app checks on each host. Separate jobs started from the [sparse desktop checkout](../../docs/integration.md#get-the-source), installed outside the checkout in a path containing a space, built the slider and generated its local Rust API reference. These jobs cover the source installer. The packaged jobs below exercise running windows.

| Host | Source build |
| --- | --- |
| [macOS 26](https://github.com/cloakyard/glassloom/actions/runs/50345034568/job/155307278376) | Default Metal starter |
| [Windows Server 2022](https://github.com/cloakyard/glassloom/actions/runs/50345034568/job/155307278403) | Git Bash with `python`, MSVC, default opaque and opt-in `windows-glass` builds |
| [Ubuntu 24.04](https://github.com/cloakyard/glassloom/actions/runs/50345034568/job/155307278192) | Linux starter with the vendored wgpu renderer |

On Debian 13, the [Linux source starter](../../docs/integration.md#run-the-candidate) ran in Xvfb with Mesa software Vulkan. The [AT-SPI probe](../../ports/linux/verify-slider.py) read 50 initially, 55 after Right and 50 after Left. Setting 73, −10, 110 and 50 returned 75, 0, 100 and 50. A separate app using `--library-only` with the [Linux path dependencies](../../docs/integration.md#try-02-in-an-existing-app) passed `cargo check --locked` with the starter lockfile.

The [Web build comparison](https://github.com/cloakyard/glassloom/actions/runs/50345630544) produced identical output under normal checkout and automatic CRLF conversion. In the [Volume example](../../docs/integration.md#run-the-web-preview), Right changed the readout from 50% to 51% in Chromium, Firefox and WebKit. The material stayed at Regular. This checks browser behavior on Linux. Physical phone and GPU coverage remains open.

### Archive identity

Rust 1.100.1 packaged Glassloom and 12 renderer dependencies using the [reviewed lockfile](Cargo.lock). Cargo’s workspace publish dry run produced identical bytes. The [independent Ubuntu rebuild](https://github.com/cloakyard/glassloom/actions/runs/50312040078/job/155192511804) matched all [13 SHA-256 checksums from that run](https://github.com/cloakyard/glassloom/blob/91ac8d9e/release/0.2.0/SHA256SUMS). Each consumer verifies the transferred archives, adds only `glassloom` as a direct dependency and resolves the renderer for its host.

The [Linux material change](../../evidence/performance/materials/README.md) and updated [Orbit artwork link](../../crates/glassloom/README.md) affected three archives. Glassloom, the Linux host and its wgpu renderer have new hashes. The other ten match the [previous candidate](https://github.com/cloakyard/glassloom/blob/6535d6280a91819d8d3dacf3ba183a15a68615d2/release/0.2.0/SHA256SUMS).

### Packaged apps

All three hosts ran the toolbar example from the installed README as a Rustdoc test. They built their windows from the installed `examples/slider.rs`. The API counts below exclude the README test.

| Runner | Selected packages | Original API | Additional API | Window and input checks |
| --- | ---: | ---: | ---: | --- |
| [macOS 26 arm64](https://github.com/cloakyard/glassloom/actions/runs/50312040078/job/155192840771) | 2 | 16 passed | 28 passed | The running AXSlider matched the [reference](../../evidence/interaction/slider/macos/ax.json). It took focus, stepped from 50 to 55 and back, snapped 73 to 75 and clamped −5 and 110 to 0 and 100. |
| [Ubuntu 24.04 x86-64](https://github.com/cloakyard/glassloom/actions/runs/50312040078/job/155192840565) | 12 | 16 passed | 28 passed | Xvfb and AT-SPI reported a 0–100 slider in steps of 5. The initial value was 50. Writing 73, 2, 98 and 49 returned 75, 0, 100 and 50. |
| [Windows Server 2022 MSVC](https://github.com/cloakyard/glassloom/actions/runs/50312040078/job/155192840898) | 2 | 16 passed per build | 27 passed per build | Opaque and D3D11 builds both ran the slider and surface checks. One file operation test is Unix-only. |

On Windows the two samples behind Clear measured RGB (134, 209, 199) and (255, 204, 155). Opaque returned (229, 233, 235) at both locations. Switching on glass changed 15,481 capsule pixels. Both variants preserved the sampled region through resize and restoration at 96 DPI. This verifies the feature switch. It gives no estimate of physical GPU timing or error against SwiftUI.

The [Windows integration run](https://github.com/cloakyard/glassloom/actions/runs/50312040094) passed shader, native and screenshot checks. The [native job](https://github.com/cloakyard/glassloom/actions/runs/50312040094/job/155192511498) passed 247 Rust tests across four suites. The [SwiftUI comparison](https://github.com/cloakyard/glassloom/actions/runs/50312040094/job/155215692209) verified eight keyboard checkpoints and both window returns, matched ten plain text ranges and three protected field states, and checked 20 sidebar states. Some visual differences remain. In the form comparison, text edges differed by up to 9.5 pt and the switch position by 5 pt.

That desktop renderer was unchanged from the [earlier three-host run](https://github.com/cloakyard/glassloom/actions/runs/50306002965). The [Metal replay](https://github.com/cloakyard/glassloom/actions/runs/50306003071) and [D3D11 readback](../../evidence/windows/warp/regions/mips/warp.txt) matched full-frame draws exactly when alternating Frosted and Clear on a reused texture. The two larger Clear cases stayed within 1/255 per channel. The [recorded comparisons](../../docs/research.md#filtering-depth-per-pass) include 18 Metal scenes and 15 WARP scenes.

## Browser prototype

The [standalone Web build](../../evidence/web/consumer.json) passed on Chromium, Firefox and WebKit. It ships separately. The [native comparison and optical replay](https://github.com/cloakyard/glassloom/actions/runs/50313413772) check 2,592 Rust and JavaScript parameter combinations and 24 registered frames per browser renderer. The [workbench](../../ports/web/README.md#measure-a-saved-profile) also checks 18 selectable scenes per renderer, including Frosted and inactive windows. The [ordered layer check](../../site/scripts/capture-web-glass.mjs) compared shared snapshots with one fresh image per control. The pixels matched on both browser renderers, including overlapping foregrounds, clipped minification and [all 81 four-layer material combinations](../../evidence/web/filtering.csv). All 18 [offline demos](../../site/scripts/test-offline.mjs) passed on Chromium with WebGL 2 on SwiftShader and on Firefox and WebKit with opaque rendering. Hardware and mobile browser behavior still require device checks.

The [browser snapshot comparison](../../evidence/web/sample-regions.json) matched the full-copy pixels on both renderers at 1×, 1.25×, 1.5× and 2×. Two Clear controls at 2× reduced the first 1080p copy from 2,073,600 to 176,960 pixels. This measures copy area only. The [WebGPU chart](../../evidence/web/glass/results.json) still has a 7.6/255 interior difference from Metal on dark increased-contrast Regular steps. Keep this scene open when comparing the two contrast calibrations.

## Publication checks

The [homepage film](https://glassloom.cloakyard.com/#film) passed its production checks after [PR #14](https://github.com/cloakyard/glassloom/pull/14). The [live check](../../site/scripts/test-release-links.mjs) followed all five links from the crate README, including the previous film location. The updated Orbit cut, poster and captions matched the reviewed files. The current and previous films passed [download and seek checks](../../site/scripts/test-film-delivery.mjs), including suffix ranges, out-of-bounds requests and stale validators.

The public install guide still targets 0.1.0. Its copyable commands matched the default and Windows D3D11 instructions. The [downloadable slider](https://glassloom.cloakyard.com/source/registry-slider.rs.txt) matched the published example. The [API index](https://docs.rs/glassloom/0.1.0/glassloom/) and [slider reference](https://docs.rs/glassloom/0.1.0/glassloom/struct.GlassSlider.html) both loaded.

The crates.io check matched the index entries and downloaded archives of all 13 packages at 0.1.0. All 13 upgrades to 0.2.0 were pending. A fresh [publish dry run](README.md#before-publishing) selected those 13 packages from the retained workspace and reproduced all 13 reviewed hashes. The reviewed 0.2 lockfile no longer includes `proc-macro-error2`. The macOS desktop renderer and nine dependencies still use `block 0.1.6`.

## Follow-up

- Address Cargo’s future-compatibility warning for `block 0.1.6` on macOS before changing the supported Rust toolchain.
- Track optical and hardware validation in the [roadmap](../../docs/roadmap.md#release-milestones).
- After publication, match public index entries and downloads against the reviewed checksums. Record the [public installs](README.md#before-announcing) separately.
