# Glassloom 0.2.0

**Unpublished developer preview candidate.** The [published crate](https://crates.io/crates/glassloom/0.1.0) is still 0.1.0. The [0.2 film](../../site/public/media/glassloom-0.2-preview.mp4) shows the shared glass shader in a music player concept and compares Clear and Regular with SwiftUI. The [Metal timings](../../docs/research.md#metal-frame-times) come from a separate toolbar benchmark.

## What changed since 0.1.0

- **Glass.** The shared material limits how far a capsule can reach into its backdrop at the rim. On the 2× light chart, the Regular rim error against SwiftUI dropped from 20.60 to 16.02 out of 255. The interior measured 6.37. [Regular calibration](../../docs/research.md#regular-capsule-calibration) · [Clear reflections](../../docs/research.md#clear-rim-calibration)
- **Rendering.** Metal and D3D11 use smaller backdrop copies for Clear and 1× Regular surfaces. Clear passes that only read the original image now [skip mipmap generation](../../docs/research.md#filtering-depth-per-pass) on all four platforms. The 1080p Metal replay copied 64.4% fewer pixels for two 2× Clear controls. The largest difference from full-frame rendering was 1/255 per channel. [Copy measurements](../../docs/research.md#sampling-only-the-required-levels) · [GPU timings for shared toolbars](../../docs/research.md#metal-frame-times)
- **Tables.** Sort, select ranges, move siblings, hide or reorder columns and enter exact widths. Save column order by key so it survives changes in the data. [Table integration](../../docs/integration.md#build-a-table)
- **Window layout.** Group toolbar commands, move them into overflow as space shrinks and keep state in the host. Navigation columns and inspectors accept limits. [Adaptive toolbar](../../docs/integration.md#adapt-a-toolbar-to-available-width)
- **Input and access.** Larger hit areas, direct contact routing, interrupted drags and keyboard alternatives have dedicated examples. Screen reader and physical device checks vary across controls. [Touch by platform](../../docs/roadmap.md#touch-support-across-platforms)
- **Web.** The browser prototype uses app-supplied backdrops, native HTML controls and WebGPU, WebGL 2 or opaque rendering. Independent surfaces can [share a backdrop](../../ports/web/README.md#layer-glass-over-scrolling-content) while preserving foreground order. Its [calibration workbench](../../ports/web/README.md#tune-a-shared-glass-profile) measures the live material against SwiftUI and exchanges profile files with Rust. The browser module ships separately from the Rust packages.

## Try the candidate

From a `dev` checkout, use Python 3.11 or newer, Git and Rust with the [platform prerequisites](../../docs/integration.md#start-a-standalone-app). Choose a new directory. On Windows use Git Bash with the MSVC toolchain and substitute `python` if necessary.

```sh
python3 scripts/install ../glassloom-02
cd ../glassloom-02
cargo run
```

On Windows, repeat with `cargo run --features windows-glass`. The first run uses opaque surfaces. This starter vendors the development sources. The registry rehearsal below tests the compressed packages in a fresh app.

## Upgrade an existing app

1. Once the crates are published, explicitly update the dependency to `glassloom = "0.2.0"`. Cargo keeps a `0.1` requirement within the 0.1 series. Preserve `features = ["windows-glass"]` if you opted into D3D11.
2. Import GPUI from `glassloom::gpui`. Linux uses the re-exported `glassloom::gpui_linux` for startup. See the [standalone window](slider.rs). Linux moves to wgpu 31.0.1. Check for duplicate renderer types if you also depend on wgpu directly.
3. On macOS and Windows, custom implementations of `gpui::http_client::HttpClient` need to drop `type_name` for `gpui_http_client` 0.3.0. Import `anyhow::Result` directly if you relied on the old HTTP re-export. Apps using the default client need no HTTP changes.
4. Check resizing callbacks. `GlassSplitView` previews changes during the drag and calls `.on_resize` once on release if the displayed size changed. Test cancellation and keyboard edits too.

The [0.1 consumer suite](../../crates/glassloom/tests/api_0_1.rs) and [additional calls](../../crates/glassloom/tests/api_dev.rs) exercise the packaged API. Clear, Regular and Frosted retain strengths 0, 0.5 and 1.

## Reproduce the release checks

Use Rust 1.100.1 and a fresh destination. Run from the repository root.

```sh
python3 -m unittest discover -s scripts -p 'test_registry*.py'
python3 scripts/registry_status.py
python3 scripts/check-registry prepare target/glassloom-0.2.0
cmp release/0.2.0/Cargo.lock target/glassloom-0.2.0/workspace/Cargo.lock
(cd target/glassloom-0.2.0/archives && shasum -a 256 -c ../../../release/0.2.0/SHA256SUMS)
```

The [lockfile](Cargo.lock) pins the combined release workspace. The builder compares the 13 packaged archives with Cargo’s publish dry run. A clean rebuild must match [all 13 hashes](SHA256SUMS). If any package input changes, regenerate in a new directory with `prepare-dev`, review both files and rerun the checks. The preflight distinguishes pending upgrades from occupied names and unexpected bytes. Use `--version 0.1.0` to verify the previous release.

The [workflow](../../.github/workflows/release-candidate.yml) transfers the same archives to each consumer. Cargo resolves the package README and example from the installed crate. Rustdoc runs the [toolbar snippet](../../crates/glassloom/README.md#give-three-buttons-one-surface) with only the public dependency, and the live app uses the packaged slider. The [candidate run](https://github.com/cloakyard/glassloom/actions/runs/50306002965) records the results. See the [verified consumer results and remaining checks](verification.md).

| Host | Rehearsal using the verified archives |
| --- | --- |
| macOS | `python3 scripts/check-registry host --archives target/glassloom-0.2.0/archives` runs both API suites and opens the slider in a graphical session. The external AX client needs Accessibility access to check focus, increments and clamping. |
| Linux | Run the same `host` command in an AT-SPI session with Xvfb, D-Bus and software Vulkan as configured in the workflow. It checks the initial slider value, snapping, both limits and a return to the midpoint. |
| Windows | Install `ports/windows/requirements.txt`, then run `python scripts/check-registry windows --archives target/glassloom-0.2.0/archives` to exercise opaque and D3D11 builds, including slider and surface captures. |

## Before announcing

Check that the [verified archives and live slider results](verification.md) still match the build you plan to publish. Keep Windows and Linux hardware validation, display scaling, touch hardware and assistive technology limits visible in the [roadmap](../../docs/roadmap.md). Before publishing, check that the [film page](https://glassloom.cloakyard.com/showcase/preview/), its captions and the [platform prerequisites](https://glassloom.cloakyard.com/docs/start-a-standalone-app/) are live. The crates.io README links directly to them. After publication, run **Release candidate** with **Install the released version from crates.io** enabled. It runs `python3 scripts/registry_status.py --require-published` and `python3 scripts/check-registry public` on clean desktop hosts. It pins the direct dependency to `=0.2.0` and repeats the window checks, including both Windows builds. Check the public rustdoc links. Update the install examples only after the registry checks pass.
