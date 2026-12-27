# Estuary standalone starter

On December 28, 2026, all 13 source starters built outside the checkout
on ARM64 macOS 27.3.1 with stable Rust 1.101.0. The
[starter check](../../../../scripts/check-starters) regenerated each app's
sources and manifest in a temporary directory with a shared vendored
runtime. The new `tab-search` starter includes both landscape JPEGs.

| Check | Result |
| --- | --- |
| macOS source builds | 13 of 13 built, including Estuary |
| Rustdoc | Generated the 0.3.0-dev.1 reference. The development API check passed. The index linked all six tab drag and Search types. Checked 13 methods including cancellation, hit testing and pressed plate geometry. |
| Separate Estuary install | Built the binary and passed all 7 tests, including duplicate presses followed by Escape and late releases |
| Linux and Windows | Cargo metadata identified the expected binary in 13 of 13 manifests on each target |
| Python tests | 9 installer tests and 21 registry tests passed |

## Reproduce

From the repository root, use a fresh output directory and a separate
app path outside the checkout.

```sh
export CARGO_TARGET_DIR="$(mktemp -d)"
export CARGO_BUILD_JOBS=5 CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
python3 scripts/check-starters
python3 scripts/check-starters --platform windows --metadata-only
python3 scripts/check-starters --platform linux --metadata-only
python3 -m unittest discover -s scripts -p test_install.py
python3 -m unittest discover -s scripts -p 'test_registry*.py'
app="$(mktemp -d)/Estuary photos"
python3 scripts/install --starter tab-search "$app"
(
  cd "$app" || exit 1
  cargo build --bin glassloom-app
  cargo test --locked --bin glassloom-app
)
```

The API check ran `verify_reference` from
[check-registry](../../../../scripts/check-registry) on
`$CARGO_TARGET_DIR/doc` with `development=True`. The extra page checks
covered `GlassTabDrag`, `GlassTabDragFrame`, `GlassTabSearch`,
`GlassTabSearchFrame`, `GlassTabSearchStage` and `GlassTabSearchTarget`.

This run used the development sources. It did not launch a window, drive
physical input, build on Linux or Windows, or install a published package.

## Installation from the development archives

On the same Mac, the local registry rehearsal generated 13 checksummed Cargo archives and compared them with a publication dry run. A fresh consumer installed Glassloom from the temporary file registry. All 13 examples built, including `tab_search` with the coast and river photos. The packaged Rust API check, four documentation tests, 50 external API tests and the macOS slider accessibility check passed. The slider reported its name, focus, limits and the increment from 50 to 55 followed by a decrement to 50.

```sh
python3 scripts/check-registry prepare-dev target/estuary-candidate
python3 scripts/check-registry host --archives target/estuary-candidate/archives
```

Use a fresh candidate directory. Both steps are local checks. The 0.3 archives remain unpublished. The Mac result does not verify Linux or Windows builds, display output or tab accessibility.
