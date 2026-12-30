# Postcard in the Windows share flyout

**Verified for the Windows 11 ARM64 VM.** On December 30, 2026, Windows 11 ARM64 build 26300.10251 in UTM 5 ran the [Postcard example](../../../crates/glassloom/examples/postcard.rs) with Windows glass enabled at 96 DPI. The host was an M2 Max running macOS 27.3.1. The [desktop comparisons](../postcard-preview/README.md) cover the review against SwiftUI. This study checks the transition from that review into the system share window.

In the original implementation the first text handoff reported `HandedOff` as soon as Windows requested data. A diagnostic run then observed the shell cancel that same request on Close. The [Windows backend](../../../crates/glassloom/src/share/windows.rs) now keeps the package and both event subscriptions alive until completion, cancellation or timeout. It releases the data request subscription before another review can start.

## Native flyout

In its default mode the [driver](../../../ports/windows/share-windows.ps1) pressed Space on the focused Share button, clicked the review's Share button, then used Windows UI Automation to identify the foreground shell and invoke only Close or Copy link. The replay checks six consecutive presentations in one process. The [recording](session.json) contains no provider list, suggested contacts or prior clipboard data.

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

## Local delivery and return to Share

The [temporary receiver](../../../ports/windows/postcard-receiver/README.md) registered as a Windows share target. Two [six-case runs](delivery.json) on the animated build produced identical results, matching the pre-animation run. Space opened the review and a pointer click opened the Windows picker. UI Automation invoked the named test app or Close.

| Cases per run | Receiver | Callback |
| --- | --- | --- |
| Two URL deliveries | Text and WebLink both retained `?bay=west&stop=jetty#sunset` | One HandedOff each |
| Two text deliveries | Bullet, ampersand and punctuation intact, no WebLink | One HandedOff each |
| One Close per payload | No receipt or completion marker | One Cancelled each |

No callback preceded selection. The receiver read the payload before reporting completion. In all six cases the UI Automation listener recorded a change from disabled to enabled on Share at return, and the focused opener accepted the next command. The listener used cached button names and event values because querying the inactive owner directly had previously stalled the shell. The receiver was uninstalled after testing.

In the [virtual keyboard replay](keyboard.json), UTM sent PC scan codes 1 and 129 twice per flyout. Windows observed each key down and up with the Close button focused. Text and URL stayed open, with zero early callbacks, matching the guest-injected result. The app's own review closes on Escape.

## Review motion

The [SwiftUI comparison](../../../docs/research.md#sheet-motion-and-focus) supplies the shared sheet timing. The fixed-height review travels from the lower edge while the backdrop darkens. [Mac window captures](../postcard-preview/motion/README.md) separately cover reversing the transition early.

The Windows driver sampled one client column at x = 20 in the 640 × 480 window. Each row records elapsed milliseconds from Space or Escape, the red channel at y = 110 and 415, and the first row from 180 through 459 that differs from the background by at least 12 levels. A value of 460 means no edge was found. Only changed observations and one final sample after 950 ms are retained. Each run opened and dismissed text and URL twice.

| Eight transitions per run | Distinct intermediate edge positions per transition | Time to stable pixels |
| --- | ---: | ---: |
| [Before](before.json), client animation enabled | 0 | 17–25 ms |
| [Fixed-height entry and cancellation](motion.json) | 11–13 | 265–299 ms |
| [Reduced motion](reduced.json) | 0 | 15–33 ms |

A repeat of the animated run gave 11–13 intermediate positions and 266–308 ms. All four cycles per run restored focus and issued one cancellation each. The system animation preference was restored and checked. These times include command dispatch and screen sampling. They measure the review's transition and cannot establish GPU frame time or the native shell's animation cadence.

## Reproduce

Run the following in a prepared Windows checkout on a disposable English Windows 11 desktop with an empty clipboard. Give each run a fresh output directory. The script skips complex clipboard formats and restores plain text after the copy.

```powershell
cargo test --locked -p glassloom --features windows-glass --lib share::windows::tests -- --nocapture
cargo build --locked -p glassloom --features windows-glass --example postcard
.\ports\windows\share-windows.ps1 -Executable .\target\debug\examples\postcard.exe -OutputDirectory .\target\flyout
python scripts/verify-share-windows.py target/flyout/session.json
```

For the recorded ARM guest, the Mac built the example with [the Windows cross-build helper](../../../scripts/build-windows-arm64) and verified the transfer before launch. To grade the saved run use `python3 scripts/verify-share-windows.py`.

Run each mode below in a fresh PowerShell process on the same disposable desktop. Keep the Postcard window visible. Use the recorded light background and dark review appearance. The last mode temporarily disables client animations in the test session and restores the previous setting on exit.

```powershell
.\ports\windows\share-windows.ps1 -Executable .\target\debug\examples\postcard.exe -OutputDirectory .\target\motion -ReviewMotion
.\ports\windows\share-windows.ps1 -Executable .\target\debug\examples\postcard.exe -OutputDirectory .\target\reduced -ReviewMotion -ReduceMotion
python scripts/verify-share-windows.py --motion target/motion/session.json --reduced target/reduced/session.json
```

For the independent keyboard run, use `-ExternalEscape` with a new output folder. While the matching foreground Close button has focus the driver writes a `ready-escape-{link,text}-{0,1}` marker. Send one Escape down and up per marker within 20 seconds, holding for about 140 ms. Grade with `--keyboard path/to/session.json`. Follow the [receiver instructions](../../../ports/windows/postcard-receiver/README.md) for delivery.

The scope excludes a physical keyboard, Narrator speech, other apps and accounts, other scales and native shell frame timing. Success here means the local target read the data and completed the share. It makes no claim about delivery by a remote service.
