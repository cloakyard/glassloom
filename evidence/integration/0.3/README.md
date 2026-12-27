# Glassloom 0.3 development rehearsal

The [latest rehearsal](packaged/README.md) installs all twelve examples from Cargo on Mac and Linux. The earlier checkpoint below covers local development packages on Apple silicon, macOS
27.3.1 (26C91), Xcode 27.3 (27C47) and stable Rust 1.101.0. It used
the 0.3.0-dev.1 sources on December 27, 2026. The registry rehearsal
used the Rust tree from `7489e0264`. No artifacts were published.

| Check | Result | Limits |
| --- | --- | --- |
| Desktop source | All eight [starters](../../../docs/integration.md#choose-a-desktop-starter) compiled on Mac. The example binaries share a fresh vendor tree. | The cross-host Windows and Linux runs checked the generated Cargo targets only. |
| Distribution | All [13 Rust archive hashes](development-crates.sha256) matched after Cargo’s publish dry run. | Development dependency resolution can change on a later date. These hashes describe this rehearsal only. |
| Installed Mac app | The app resolved a single direct dependency and two packages from the local registry. Four documentation tests and 46 external API tests passed. | No physical keyboard, pointer or touch comparison. |
| Slider accessibility | The live Metal app exposed a focused AXSlider named Glass strength. AXIncrement moved 50 to 55 and AXDecrement returned 50. | This is a [programmatic accessibility check](../../../scripts/check-slider-access). VoiceOver speech remains separate. |
| Browser distribution | The [Web run](web.json) verified 80 checksums, identical repeat ZIPs and matching React builds from sources and the archive. Chromium, Firefox and WebKit ran the extracted demos. | Headless browser input on macOS. Device GPU, physical pen and software keyboard coverage remain open. |

To repeat, use a full development checkout. Run the [Mac package
rehearsal](../../../docs/integration.md#check-the-development-packages-on-mac)
and the [Web consumer checks](../../../ports/web/README.md). The following
source checks prepare isolated paths and open no windows.

```sh
python3 scripts/check-starters
python3 scripts/check-starters --metadata-only --platform windows
python3 scripts/check-starters --metadata-only --platform linux
```

On a Windows host, use Git Bash and `python scripts/check-starters` to
build both opaque and D3D11 variants. On Linux, run the first command
after [installing development packages](../../../docs/integration.md#linux-setup).
