# Sharing a postcard

Use the [example](../../../crates/glassloom/examples/postcard/scene.rs) to review a web link or a short message. The four segments use the same two payloads. The first supplies both image and icon, the second only an icon, and the last two omit the preview entirely. Press P, I, T or L to switch. Choose Share to review the item.

The [29 inputs](../../../ports/postcard.steps) exercise one GPUI window per run. The replay substitutes a destination named Choose… which cancels for Photo, fails for Icon and accepts for Link. It checks the exact selected value before responding. The interactive example uses the system destination. The replay never opens a mail client or sends an item.

| Recording | Conditions | Checks |
| --- | --- | --- |
| [macOS](mac/results.json) | macOS 26.7.3 at 1× with Reduce Transparency and Reduce Motion on | Key window, title, image, fallback, status and clipboard |
| [Windows](windows/results.json) | Windows Server 2022 at 96 DPI | Foreground window, client size, image, fallback, status and clipboard |
| [Linux](linux/results.json) | X11 and Wayland at 1× and 2× on software Vulkan | Same review, outcome and clipboard checks plus AT-SPI selection, action order and focused role |

Each run records eight completions in `actions.tsv`. The two Copy entries contain the text read back from the platform clipboard. The verifier matches the complete sequence and the corresponding status colors. It counts pixels from the postcard palette, compares title and payload regions independently, distinguishes the two fallback glyphs and checks that reopening a review restores the same content.

Run `python3 scripts/verify-postcard.py` to check the archive. Use `scripts/compare-studio-linux --postcard` on an equipped Linux host to replay in private display sessions. The [desktop replay workflow](../../../.github/workflows/studio-runtime.yml) records the other two hosts. Use `python3 scripts/verify-postcard.py --desktop PATH` on either extracted artifact. The first desktop artifacts came from [this run](https://github.com/cloakyard/glassloom/actions/runs/49458948614).

Run `cargo test --locked --manifest-path ports/linux/Cargo.toml --lib share::` with `dbus-daemon` installed to exercise the real ashpd client against a private OpenURI service. The test checks the chooser flag, the recipient-free draft and all three portal response codes. It does not launch a desktop handler.

Still open are live service choice and cancellation, native preview comparisons, spoken output and testing on physical displays. Windows reports the data request before the user finishes in the flyout. A handoff never confirms delivery. This first implementation shares one text item or web URL. The artwork is for display only.
