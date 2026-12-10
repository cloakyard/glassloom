# Glassloom 0.1.0

Glassloom’s first planned crates.io release is a developer preview for native Rust apps. One dependency provides Clear, Regular and Frosted surfaces, continuous glass strength and GPUI controls. Windows uses opaque surfaces by default and offers D3D11 glass through the `windows-glass` feature. macOS uses Metal. Linux uses wgpu under X11 and Wayland. See the [public API checks](../../crates/glassloom/tests/api_0_1.rs), [platform support](../../docs/integration.md#platform-support) and [open parity work](../../docs/roadmap.md).

Watch the [28-second preview](../../site/public/media/glassloom-0.1-preview.mp4) for a scrolling coffee photograph, the material-strength API, a drag paired with SwiftUI and matching Settings edits on three desktops. The film uses the recorded comparisons and an original musical cue. Rebuild it with `python3 scripts/render-preview-film.py` using Pillow, NumPy and FFmpeg.

## Try the release after publication

From an empty Rust app, run `cargo add glassloom@0.1.0`. To use D3D11 glass on Windows, add `--features windows-glass`. Save the [standalone slider](slider.rs), also included in the crate as `examples/slider.rs`, as `src/main.rs` and run `cargo run`. The sample depends only on Glassloom. It shows the Linux platform initialization and the shared control API. Install the [system build prerequisites](../../docs/integration.md) for your platform first.

## Reproduce the candidate

Use Rust 1.100.1, Python 3.11 or newer, Git and the tools used by the [installer](../../scripts/install). From the repository root, choose a new output directory.

```sh
python3 scripts/check-registry prepare target/glassloom-0.1.0
(cd target/glassloom-0.1.0/archives && shasum -a 256 -c ../../../release/0.1.0/SHA256SUMS)
```

The builder stages the patched renderer sources, uses the [release lockfile](Cargo.lock) and runs Cargo’s workspace publish dry run. It checks the 13 compressed archives against Cargo’s publish output before retaining them. The [reviewed checksums](SHA256SUMS) identify the exact library and 12 renderer packages. The release workspace is under `workspace/`. The temporary registry and its archives are under `archives/`. Glassloom ships its MIT license and third-party notice. Each modified GPUI package ships its Apache-2.0 license and attribution.

On macOS with Xcode, Accessibility access and Docker, run the following against those same archives.

```sh
python3 scripts/check-registry both --archives target/glassloom-0.1.0/archives
```

On Windows, transfer the complete `archives` directory and verify the checksums. With MSVC, Rust, Git, Python, Pillow, NumPy and comtypes installed, run the following in the checkout.

```powershell
python scripts/check-registry windows --archives target/glassloom-0.1.0/archives
```

The [candidate workflow](../../.github/workflows/release-candidate.yml) rebuilds the archives on Ubuntu, checks them against the recorded hashes and passes those exact bytes to Windows. Its native test builds the slider, runs the external API suite and compares a live glass surface with the opaque fallback before and after a window resize.

## Publish and verify the public install

For a first release, verify the maintainer email in the crates.io account settings. Set up a publishing token for the release account using the interactive `cargo login --registry crates-io` prompt in the Cargo environment that will perform the upload. The candidate builder and local consumer checks run without a publishing credential. [Cargo publishing guide](https://doc.rust-lang.org/cargo/reference/publishing.html)

1. Review the [release evidence](verification.md) and [open release checks](../../docs/roadmap.md#cratesio-release). Confirm registry access for all 13 names and the release decision. A name lookup cannot reserve a crate. Complete the Linux hardware and Windows checks in the roadmap and review Cargo’s compatibility warnings.
2. From the release commit, rebuild into an empty directory and verify the hashes. Inspect the package files before upload. Keep the reviewed workspace and lockfile together. Cargo documents publication as permanent. [Publishing on crates.io](https://doc.rust-lang.org/cargo/reference/publishing.html)
3. At release time, from the retained `workspace/`, run `cargo publish --workspace --registry crates-io --locked --no-verify`. Cargo orders the workspace dependencies. The flag skips a single-host workspace build because the renderer families target different operating systems. The external consumer checks above verify the packages on their respective targets. If an upload stops partway, check the indexed versions and their archive hashes before continuing. [Cargo publish](https://doc.rust-lang.org/cargo/commands/cargo-publish.html)
4. On each supported OS, outside the checkout, create a new empty Cargo home and app, then run the public install and slider instructions above. Check the output of `cargo tree` for the expected renderer. Copy the [compatibility test](../../crates/glassloom/tests/api_0_1.rs) into `tests/api_0_1.rs`, run `cargo test --locked`, open the window and exercise input. Record versions, adapter and the result. Check each public archive against the manifest, then tag the release commit and mark the crates.io install as available in the README and guide.
5. Build and deploy the showcase using the [site instructions](../../site/DESIGN.md#production-domain). Verify HTTPS, the guide and the downloadable standalone slider at the production domain before announcing the release.
