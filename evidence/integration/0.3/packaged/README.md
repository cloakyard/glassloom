# Installing the 0.3 examples from Cargo archives

The December 27, 2026 development rehearsal used the renderer and controls from `e752b64cb` and the updated starter packager. Two independent staging directories produced identical [hashes for 13 archives](development-crates.sha256). Each copy also matched the workspace publish dry run. We installed the archives in a temporary local registry. Nothing was published.

| Consumer | Resolution and build | Live accessibility input |
| --- | --- | --- |
| Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0 | Two registry packages, four documentation tests, 48 external API tests and twelve examples | The [AXSlider](../../../../scripts/check-slider-access) started focused at 50, incremented to 55 and returned to 50. Setting 73 gave 75. Values outside the range clamped to 0 and 100. |
| Debian 13 ARM64 container, Rust 1.100.1, Xvfb and software Vulkan | Twelve registry packages, four documentation tests, 48 external API tests and twelve examples | [AT-SPI](../../../../ports/linux/verify-slider.py) reported Glass strength at 50, 75, 0, 100 and 50. The slider did not report focus in this Xvfb session. |

The [consumer](../../../../scripts/check-registry) first verifies a normal app has one direct dependency and that the target selects the expected renderer. It builds Rustdoc from the installed package. A second app copies the installed examples and enables JPEG decoding for the photos. The `glassloom` archive is 1,848,230 bytes including the two JPEGs. Normal library builds do not enable JPEG through the examples.

The compiled targets are `slider`, `field_cards`, `adaptive_toolbar`, `preferences`, `forms`, `touch_targets`, `indicators`, `scroll_glass`, `library`, `glass_studio`, `fieldwork` and `lightbox`. The published 0.2 slider and README also ran through the upgrade checks. Only the slider received live input in this rehearsal. The earlier [source starter checks](../desktop-starters/README.md) cover more windows with the vendored runtime. Native Windows execution, physical input, spoken feedback and hardware Vulkan remain open.

## Repeat

Run the [package rehearsal](../../../../docs/integration.md#check-the-development-packages-on-mac) twice into different empty paths. Compare the two generated `archives/SHA256SUMS` files. Dependency resolution can change between dates. Use a single set of archives on both hosts.

```sh
(cd "$candidate/archives" && shasum -a 256 -c SHA256SUMS)
python3 scripts/check-registry host --archives "$candidate/archives"
```

On Linux, install the [desktop build dependencies](../../../../docs/integration.md#linux-setup) and start an accessible display session. The [development workflow](../../../../.github/workflows/release-candidate.yml) shows the Xvfb and D-Bus setup. On Windows, run `python scripts/check-registry windows --archives target/candidate/archives` to build both renderer modes and run the slider and surface probes.
