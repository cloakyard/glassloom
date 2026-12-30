# Postcard in the Windows share flyout

**Partial.** On December 30, 2026, Windows 11 ARM64 build 26300.10251 in UTM 5 ran the [Postcard example](../../../crates/glassloom/examples/postcard.rs) with Windows glass enabled at 96 DPI. The host was an M2 Max running macOS 27.3.1. The [desktop comparisons](../postcard-preview/README.md) cover the review against SwiftUI. This study checks the transition from that review into the system share window.

In the original implementation the first text handoff reported `HandedOff` as soon as Windows requested data. A diagnostic run then observed the shell cancel that same request on Close. The [Windows backend](../../../crates/glassloom/src/share/windows.rs) now keeps the package and both event subscriptions alive until completion, cancellation or timeout. It releases the data request subscription before another review can start.

## Native flyout

The [driver](../../../ports/windows/share-windows.ps1) pressed Space on the focused Share button, clicked the review's Share button, then used Windows UI Automation to identify the foreground shell and invoke only Close or Copy link. The replay checks six consecutive presentations in one process. The [recording](session.json) contains no provider list, suggested contacts or prior clipboard data.

| Review | Shell action | Result on return |
| --- | --- | --- |
| URL | Close | One cancellation, Share focused and enabled |
| Text | Close | One cancellation, no stale URL, Share focused and enabled |
| URL | Copy link, then Close | Exact query and fragment on the clipboard, no callback until Close, then one cancellation |
| Text | Close | One cancellation, no stale URL, Share focused and enabled |
| URL | Escape twice, then Close | Still open after each Escape. One cancellation after Close, Share focused and enabled |
| Text | Escape twice, then Close | Still open with no URL after each Escape. One cancellation after Close, Share focused and enabled |

**Escape left the native flyout open.** With keyboard focus on the shell’s Close button, the driver sent two Escape key presses 1.2 seconds apart. After each one, the same shell window remained in front with Close enabled and the callback count unchanged. The recorded `openAfterEscape` counts those observations. This describes the tested Windows build and injected input. The native flyout owns keyboard routing at that point. The driver checks that Close still returns focus and never sends a keystroke to a share provider.

Each subsequent Space opened a fresh review. The local clipboard action kept the shell open. The later cancellation applies to choosing a destination. The review's own Copy action still reports `Copied` immediately. See Microsoft's [ShareCompleted](https://learn.microsoft.com/en-us/uwp/api/windows.applicationmodel.datatransfer.datapackage.sharecompleted) and [ShareCanceled](https://learn.microsoft.com/en-us/uwp/api/windows.applicationmodel.datatransfer.datapackage.sharecanceled) event descriptions.

The [WinRT readback](readback.log) checked the seven accepted [cross-platform fixtures](../../../crates/glassloom/tests/share-items.json) and four additional queries used in the Mac study. All 11 returned the approved text and title. Seven of the eight URLs also returned an identical raw and absolute URI. The internationalized address stayed text-only to avoid handing a receiver a different link.

## Reproduce

Run the following in a prepared Windows checkout on a disposable English Windows 11 desktop with an empty clipboard. Give each run a fresh output directory. The script skips complex clipboard formats and restores plain text after the copy.

```powershell
cargo test --locked -p glassloom --features windows-glass --lib share::windows::tests -- --nocapture
cargo build --locked -p glassloom --features windows-glass --example postcard
.\ports\windows\share-windows.ps1 -Executable .\target\debug\examples\postcard.exe -OutputDirectory .\target\flyout
python scripts/verify-share-windows.py target/flyout/session.json
```

For the recorded ARM guest, the Mac built the example with [the Windows cross-build helper](../../../scripts/build-windows-arm64) and verified the transfer before launch. To grade the saved run use `python3 scripts/verify-share-windows.py`.

Windows did not offer the experimental app-local provider. No account or external destination was used. Successful transfer to a receiving app remains open. An attempt to query the inactive owner through UI Automation timed out and the shell stopped opening until a guest restart. The final driver checks callback counts while the shell owns focus and queries the button only before and after. Physical keyboard dismissal, the disabled button's in-flight accessibility state, Narrator speech and displayed animation timing remain unverified.
