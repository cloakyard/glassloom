# Glassloom 0.2.0

**Unpublished developer preview candidate.** The [published crate](https://crates.io/crates/glassloom/0.1.0) is still 0.1.0. The [film](https://glassloom.cloakyard.com/#film) shows the shared glass shader in a music player. The [material comparison](https://glassloom.cloakyard.com/#compare) uses recorded SwiftUI windows. The [Metal timings](../../docs/research.md#metal-frame-times) come from a separate toolbar benchmark.

## What changed since 0.1.0

- **Glass.** The shared material limits how far a capsule can reach into its backdrop at the rim. On the 2× light chart, the Regular rim error against SwiftUI dropped from 20.60 to 16.02 out of 255. The interior measured 6.37. [Regular calibration](../../docs/research.md#regular-capsule-calibration) · [Clear reflections](../../docs/research.md#clear-rim-calibration)
- **Rendering.** Metal and D3D11 use smaller backdrop copies for Clear and 1× Regular surfaces. Clear passes that only read the original image now [skip mipmap generation](../../docs/research.md#filtering-depth-per-pass) on all four platforms. The 1080p Metal replay copied 64.4% fewer pixels for two 2× Clear controls. The largest difference from full-frame rendering was 1/255 per channel. [Copy measurements](../../docs/research.md#sampling-only-the-required-levels) · [GPU timings for shared toolbars](../../docs/research.md#metal-frame-times)
- **Frame pacing.** Metal windows can [stop repeating a confirmed scene](../../docs/integration.md#compare-presentation-policies). This is opt-in. The physical display latency targets remain open. The frame study now identifies stale repeats and measures drawable acquisition separately.
- **Interactive motion.** Switches preserve fast reversals between display callbacks. [Slider smoothing](../../docs/integration.md#add-a-glass-slider) can run on all three desktops. It leaves the value reported to the app and accessibility unchanged.
- **Linux.** Glass controls [reuse their GPU buffers and bindings](../../docs/research.md#linux-material-reuse). Moving one slider among 24 controls updated 112 material bytes. Unchanged frames uploaded none.
- **Tables.** Sort, select ranges, move siblings, hide or reorder columns and enter exact widths. Save column order by key so it survives changes in the data. [Table integration](../../docs/integration.md#build-a-table)
- **Window layout.** Group toolbar commands, move them into overflow as space shrinks and keep state in the host. Navigation columns and inspectors accept limits. [Adaptive toolbar](../../docs/integration.md#adapt-a-toolbar-to-available-width)
- **Input and access.** Larger hit areas, direct contact routing, interrupted drags and keyboard alternatives have dedicated examples. Screen reader and physical device checks vary across controls. [Touch by platform](../../docs/roadmap.md#touch-support-across-platforms)
- **Web.** The browser prototype uses app-supplied backdrops, native HTML controls and WebGPU, WebGL 2 or opaque rendering. Independent surfaces can [share a backdrop](../../ports/web/README.md#layer-glass-over-scrolling-content) while preserving foreground order. Its [calibration workbench](../../ports/web/README.md#tune-a-shared-glass-profile) measures the live material against SwiftUI and exchanges profile files with Rust. Changing only the artwork reuses material values on both browser renderers. Use [`backdropKey`](../../ports/web/README.md#reuse-an-unchanged-backdrop) to reuse static artwork while a slider changes the glass finish. WebGPU and WebGL 2 can also [reuse a stationary panel](../../ports/web/README.md#move-a-lens-over-a-stationary-panel) while a smaller lens moves over it. [Overlapping toolbars](verification.md#web-refinements) now share filtering passes. Use [Glass in motion](https://glassloom.cloakyard.com/showcase/interaction/) to compare Clear and Frosted draw intervals while moving either the lens or the artwork. The [GPU check](https://glassloom.cloakyard.com/check-gpu/) tests WebGL 2 glass pixels when WebGPU cannot offer an adapter. The browser module ships separately from the Rust packages.

## Try the candidate

The [0.2 setup and migration guide](https://glassloom.cloakyard.com/docs/try-glassloom-02/) includes a sparse checkout, a slider smoke test and the changes for existing apps. For Web, [build Volume and the interactive glass fader](https://glassloom.cloakyard.com/docs/run-the-web-preview/). See [browser startup and recovery](../../ports/web/README.md#renderer-selection-and-recovery) and [backdrop copy measurements](../../ports/web/README.md#browser-backdrop-copy-area).

From a `dev` checkout, use Python 3.11 or newer, Git and Rust with the [platform prerequisites](../../docs/integration.md#choose-your-desktop). Choose a new directory. On Windows use Git Bash with the MSVC toolchain and substitute `python` if necessary.

```sh
python3 scripts/install ../glassloom-02
cd ../glassloom-02
cargo run
```

On Windows, close the window and repeat with `cargo run --features windows-glass`. The first run uses opaque surfaces. This starter vendors the development sources. The registry rehearsal below tests the compressed packages in a fresh app.

## Upgrade an existing app

Before publication, [test 0.2 from a local path](../../docs/integration.md#try-02-in-an-existing-app). The Linux starter imports `gpui_linux` directly. The following steps apply to the packaged release.

1. Once the crates are published, explicitly update the dependency to `glassloom = "0.2.0"`. Cargo keeps a `0.1` requirement within the 0.1 series. Preserve `features = ["windows-glass"]` if you opted into D3D11.
2. Import GPUI from `glassloom::gpui`. Linux uses the re-exported `glassloom::gpui_linux` for startup. See the [standalone window](slider.rs). Linux moves to wgpu 31.0.1. Check for duplicate renderer types if you also depend on wgpu directly.
3. On macOS and Windows, custom implementations of `gpui::http_client::HttpClient` need to drop `type_name` for `gpui_http_client` 0.3.0. Import `anyhow::Result` directly if you relied on the old HTTP re-export. Apps using the default client need no HTTP changes.
4. Check resizing callbacks. `GlassSplitView` previews changes during the drag and calls `.on_resize` once on release if the displayed size changed. Test cancellation and keyboard edits too.

The [0.1 consumer suite](../../crates/glassloom/tests/api_0_1.rs) and [additional calls](../../crates/glassloom/tests/api_dev.rs) exercise the packaged API. Clear, Regular and Frosted retain strengths 0, 0.5 and 1.

## Reproduce the release checks

For the packaging rehearsal use a full checkout on Ubuntu 24.04, Rust 1.100.1, Python 3.11 or newer, Git, curl and tar. Start at the repository root with a new output directory. The following commands check the installer, package the workspace and verify the dry run without uploading anything.

```sh
python3 -m unittest discover -s scripts -p 'test_install.py'
python3 -m unittest discover -s scripts -p 'test_registry*.py'
python3 scripts/registry_status.py
python3 scripts/check-registry prepare target/glassloom-0.2.0
cmp release/0.2.0/Cargo.lock target/glassloom-0.2.0/workspace/Cargo.lock
(cd target/glassloom-0.2.0/archives && sha256sum --check ../../../release/0.2.0/SHA256SUMS)
```

The [lockfile](Cargo.lock) pins the combined release workspace. The builder compares the 13 packaged archives with Cargo’s publish dry run. A clean rebuild must match [all 13 hashes](SHA256SUMS). If any package input changes, regenerate in a new directory with `prepare-dev`, review both files and rerun the checks. The preflight distinguishes pending upgrades from occupied names and unexpected bytes. Use `--version 0.1.0` to verify the previous release.

The [workflow](../../.github/workflows/release-candidate.yml) builds the source starter and its local API reference independently on all three desktops. In a separate set of jobs, it transfers the same archives to each consumer. Cargo resolves the package README and example from the installed crate. Rustdoc runs the [toolbar snippet](../../crates/glassloom/README.md#give-three-buttons-one-surface) with only the public dependency, and the live app uses the packaged slider. The [candidate run](https://github.com/cloakyard/glassloom/actions/runs/50345034568) records the results. See the [verified consumer results and remaining checks](verification.md).

| Host | Rehearsal using the verified archives |
| --- | --- |
| macOS | `python3 scripts/check-registry host --archives target/glassloom-0.2.0/archives` runs both API suites and opens the slider in a graphical session. The external AX client needs Accessibility access to check focus, increments and clamping. |
| Linux | Run the same `host` command in an AT-SPI session with Xvfb, D-Bus and software Vulkan as configured in the workflow. It checks the initial slider value, snapping, both limits and a return to the midpoint. |
| Windows | Install `ports/windows/requirements.txt`, then run `python scripts/check-registry windows --archives target/glassloom-0.2.0/archives` to exercise opaque and D3D11 builds, including slider and surface captures. |

## Before announcing

### Before publishing

1. Reproduce the packages from the release revision. Compare the lockfile and all 13 archive hashes with the reviewed files. Confirm the [packaged apps](verification.md) passed on macOS, Linux and Windows for those hashes.
2. With the pinned [site dependencies](../../site/package.json) installed, run `npm --prefix site run test:release-links` from the repository root. The [check](../../site/scripts/test-release-links.mjs) follows the five site links in the crate README. It checks the published install commands, D3D11 feature, slider download, both source installer commands and the Web build and server commands. It also verifies the homepage film, captions, poster and byte-range seek. To rehearse against a local Worker, set `SITE_URL` to its origin. Unset it for the production check.
3. Confirm access to update all 13 existing packages. With Rust 1.100.1, run `python3 scripts/registry_status.py --candidate target/glassloom-0.2.0` against the trusted directory created by `prepare`. It verifies public downloads, checks the lockfile and dry-runs Cargo for the remaining packages. Only a match against the reviewed hashes produces a publish command. The check itself uploads nothing. It uses a fresh Cargo build directory and target directory for the dry run, even if the shell redirects builds to a shared cache. Run the printed command in the indicated workspace after all checks pass. If interrupted, repeat the check before resuming so the next command excludes completed uploads. Investigate any checksum mismatch or yanked version before continuing.
4. Keep the [hardware and accessibility limits](../../docs/roadmap.md#platform-evidence) visible. The replay results cover software Vulkan, Windows WARP and a virtual Metal device. Physical display timing, fractional scaling, touch and assistive technology coverage remain incomplete.

### After publication

Run **Release candidate** with **Install the released version from crates.io** enabled. It checks `python3 scripts/registry_status.py --require-published` and `python3 scripts/check-registry public` on clean desktop hosts. It pins the direct dependency to `=0.2.0` and repeats the window checks, including both Windows builds. After the public installs pass, verify the 0.2.0 pages on docs.rs and record the results in [verification.md](verification.md). Update the default Cargo and D3D11 commands, the downloadable slider and the version labels in the guide, README and website together. Rerun the production link check against the deployed pages before announcing the release.
