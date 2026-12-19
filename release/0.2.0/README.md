# Glassloom 0.2.0

**Developer preview awaiting publication.** [Changelog](../../CHANGELOG.md) · [Watch Orbit](https://glassloom.cloakyard.com/#film) · [Compare with SwiftUI](https://glassloom.cloakyard.com/#compare) · [Verification](verification.md)

## What’s new

- **Glass fidelity.** On the 2× light contour chart, [Regular glass rim error](../../docs/research.md#regular-capsule-calibration) fell from 20.60 to 16.02 per channel out of 255. The interior averaged 6.37.
- **Rendering.** Metal and D3D11 copy smaller backdrop regions. A [1080p Metal replay](../../docs/research.md#sampling-only-the-required-levels) copied 64.4% fewer pixels for two Clear controls at 2×. Linux [reuses material buffers](../../docs/research.md#linux-material-reuse). Unchanged frames uploaded no material data.
- **Controls.** [Adaptive toolbars](../../docs/integration.md#adapt-a-toolbar-to-available-width) move actions into overflow. [Tables](../../docs/integration.md#build-a-table) support sorting, selection ranges, row moves and persistent column layouts. [Touch targets](../../docs/integration.md#size-controls-for-touch) can grow independently of the painted surface.
- **Web.** The separate [browser module](../../ports/web/README.md) supports WebGPU, WebGL 2 and opaque controls. [Move a lens](https://glassloom.cloakyard.com/showcase/interaction/) over a stationary panel to see the shared backdrop in use.

## Try the candidate

The [0.2 setup and migration guide](https://glassloom.cloakyard.com/docs/try-glassloom-02/) includes a sparse checkout, a slider smoke test and the changes for existing apps.

**Web without a checkout.** Download [Glassloom-Web-0.2.0.zip](https://github.com/cloakyard/glassloom/actions/runs/50487493092/artifacts/17308599907) from GitHub Actions while the artifact is available. GitHub requires sign-in. Extract it and run this command from the folder containing `glassloom-web`. On Windows use `py -3` in place of `python3`.

```sh
python3 -m http.server 8080 --bind 127.0.0.1 --directory glassloom-web
```

Open [Volume](http://127.0.0.1:8080/) on the same computer and choose **Try the glass fader**. For a phone, [serve the folder over HTTPS](https://glassloom.cloakyard.com/docs/run-the-web-preview/). To rebuild the ZIP with Node 24 and Python 3.11 or newer, run `python3 scripts/package-web target/web`.

**Desktop.** From a `dev` checkout, use Python 3.11 or newer, Git and Rust with the [platform prerequisites](../../docs/integration.md#choose-your-desktop). Choose a new directory. On Windows use Git Bash with the MSVC toolchain and substitute `python` if necessary.

```sh
python3 scripts/install ../glassloom-02
cd ../glassloom-02
cargo run
```

On Windows, close the window and repeat with `cargo run --features windows-glass`. The first run uses opaque surfaces. This starter vendors the development sources. The registry rehearsal below tests the compressed packages in a fresh app.

## Upgrade an existing app

Use a [local dependency](../../docs/integration.md#try-02-in-an-existing-app) until publication. Then set `glassloom = "0.2.0"`, preserving `windows-glass` for D3D11. Use `glassloom::gpui` and, on Linux, `glassloom::gpui_linux` as in the [packaged slider](slider.rs).

Read the [upgrade checklist](../../docs/integration.md#upgrade-to-02) if you implement an HTTP client, persist split view widths or depend on wgpu directly.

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

The [workflow](../../.github/workflows/release-candidate.yml) builds the source starter and tests the same archives on all three desktops. See [host requirements and results](verification.md). After a package input changes, run `prepare-dev` in a new directory, review the lockfile and checksums, then repeat `prepare` with the reviewed files.

## Before announcing

### Before publishing

Review the [unreleased changes](../../CHANGELOG.md) against the candidate, including upgrade steps. When tagging the release, replace “Unreleased” with the release date and start a new unreleased section above it.

1. Confirm the [candidate run](https://github.com/cloakyard/glassloom/actions/runs/50481147042) passed for the reviewed hashes. Check that the crates.io token permits updates to all 13 packages.
2. Install [site dependencies](../../site/package.json) with `npm --prefix site ci`. Run `npm --prefix site run test:release-links` against the candidate site. Set `SITE_URL` for a local Worker or preview. Unset it for production. The check needs access to GitHub for the pinned starter and poster.
3. Run `python3 scripts/registry_status.py --candidate target/glassloom-0.2.0` with the trusted directory from `prepare`. It checks public downloads and dry-runs the remaining packages. It uploads nothing.
4. Only after release approval, use the command it prints in the indicated workspace. After an interruption, repeat the check to exclude completed uploads. Stop on a checksum mismatch or yanked version.

With the `v0.2.0` GitHub release still in draft, run [Attach Web ZIP to draft](../../.github/workflows/stage-web.yml) on `main` with artifact ID `17308599907` from the [tested Web build](https://github.com/cloakyard/glassloom/actions/runs/50487493092). It verifies the [Web checksum](WEB-SHA256SUMS) and leaves the release unpublished. Earlier candidates used the same filename.

### After publication

1. Run **Release candidate** with **Install the released version from crates.io** enabled. It verifies the public index, downloads and clean installs pinned to `=0.2.0`, including both Windows modes.
2. Confirm the [Rust API](https://glassloom.cloakyard.com/docs/rust-api/) built on docs.rs. Link the versioned crate and slider pages. Remove pre-publication notices from the site, guides and README together.
3. Replace the temporary Actions link above with the release asset. Download it signed out and verify the SHA-256 again.
4. With `SITE_URL` unset, run `npm --prefix site run test:release-links -- --published`. This checks the live install instructions, slider, Rust API pages, comparisons and media. Record the public results in [verification.md](verification.md).
