# Glassloom 0.1.0

[Glassloom 0.1.0](https://crates.io/crates/glassloom/0.1.0) is a developer preview for native Rust apps. One dependency provides Clear, Regular and Frosted surfaces, continuous glass strength and GPUI controls. Windows uses opaque surfaces by default and offers D3D11 glass through the `windows-glass` feature. macOS uses Metal. Linux uses wgpu under X11 and Wayland. See the [public API checks](../../crates/glassloom/tests/api_0_1.rs), [platform support](../../docs/integration.md#platform-support) and [open parity work](../../docs/roadmap.md).

Watch [The cover shot](https://glassloom.cloakyard.com/showcase/preview/), a 24-second introduction filmed in Fieldwork, a working Rust photo viewer. Browse two frames, drag the zoom percentage to magnify the surf and mark a cover pick. The [film sources](../../artwork/film/README.md) include the window recording, gesture timings and original acoustic score.

## Try the developer preview

From an empty Rust app, run `cargo add glassloom@0.1.0`. To use D3D11 glass on Windows, add `--features windows-glass`. Save the [standalone slider](slider.rs), also included in the crate as `examples/slider.rs`, as `src/main.rs` and run `cargo run`. The sample depends only on Glassloom. It shows the Linux platform initialization and the shared control API. Install the [system build prerequisites](../../docs/integration.md) for your platform first.

## Reproduce the candidate

Use Rust 1.100.1, Python 3.11 or newer, Git and the tools used by the [installer](../../scripts/install). Use Python 3.11 or newer for packaging and registry checks. If the macOS system interpreter is older, set `PYTHON` to the newer interpreter. To match the reviewed 0.1.0 checksums, run these commands from the root of a checkout at [v0.1.0](https://github.com/cloakyard/glassloom/tree/45646293f05b9f3e2e9dc4e56b0a31e4c2622846). Choose a new output directory. Running the same preparation on `dev` rehearses packaging the current source, which produces a different library archive.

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

Verify the maintainer email in the [crates.io account settings](https://crates.io/settings/profile). Create a short-lived token with the **publish-new** scope covering `glassloom` and the twelve `glassloom-*` packages. From the Cargo environment you will use for the upload, run `cargo login --registry crates-io` and enter the token at its prompt. The web login authenticates the browser. Cargo uses its own credentials. A publish dry run succeeds without a token. [Cargo publishing guide](https://doc.rust-lang.org/cargo/reference/publishing.html)

1. Review the [release evidence](verification.md) and the physical GPU checks in the [roadmap](../../docs/roadmap.md#cratesio-release). Check the public registry with `python3 scripts/registry_status.py` from the checkout. This reads the lockfile and reviewed checksums, verifies any indexed 0.1.0 archives against their downloaded bytes and lists outstanding packages in dependency order. A missing index entry leaves the name unreserved.
2. From the release commit, rebuild into an empty directory and verify the hashes. Keep the reviewed workspace and its lockfile together. Cargo treats an uploaded version as permanent. [Publishing on crates.io](https://doc.rust-lang.org/cargo/reference/publishing.html)
3. For the authorized release, use the retained `workspace/` and publish the pending packages in the printed order with `cargo publish -p PACKAGE --registry crates-io --locked --no-verify`, replacing `PACKAGE` with each name. The external consumer tests verify builds on their respective platforms. The default first-release allowance is five new crates, followed by one more every ten minutes. Budget at least 80 minutes for thirteen new names with a full initial allowance. On a rate limit, wait until the registry’s suggested time. After any interrupted upload, check the public state again. If Cargo reported acceptance, allow the index to update before retrying. For a checksum mismatch, a yanked version, or an unexpected existing name, resolve the discrepancy before proceeding. After the final upload, run `python3 scripts/registry_status.py --require-published` from the checkout. [crates.io rate limits](https://crates.io/docs/rate-limits) · [Cargo publish](https://doc.rust-lang.org/cargo/commands/cargo-publish.html)
4. On each supported OS, outside the checkout, create a new empty Cargo home and app, then run the public install and slider instructions above. Check the output of `cargo tree` for the expected renderer. Copy the [compatibility test](../../crates/glassloom/tests/api_0_1.rs) into `tests/api_0_1.rs`, run `cargo test --locked`, open the window and exercise input. Run `python3 scripts/check-registry public` on each desktop for the clean public install, renderer dependency check, API tests and slider input replay. Linux needs an active display and AT-SPI. The Windows release-candidate workflow accepts the `public_install` input and exercises both feature configurations. Record versions, adapter and the result. Check each public archive against the manifest, then tag the release commit and mark the crates.io install as available in the README and guide.
5. Build and deploy the showcase using the [site instructions](../../site/DESIGN.md#production-domain). Verify HTTPS, the guide and the downloadable standalone slider at the production domain before announcing the release.
