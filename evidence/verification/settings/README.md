# Library windows and Settings

The [SwiftUI Library](../../../reference/interaction/LibraryReference.swift) supplies the reference for two independent windows and one shared set of preferences. The verified `WindowGroup` workflow opens a sibling, keeps the filters separate and routes typing back to the correct owner after two closes. The `Settings` workflow covers repeated opening, Profile, Show previews, Label size, a held slider, dismissal and sharing edits across those windows.

## Web keyboard and input recovery

Holding Return on Open Settings used to close and reopen the dialog on repeat. Holding it on Done produced the reverse sequence. The opener and dialog now ignore those repeats. Settings and sheets share [Tab traversal](../../../ports/web/contact.mjs) that checks the available controls on each step. When closing interrupts a composition without a final event, the next opening shows the last committed Profile and accepts new input.

On December 28, 2026, Playwright ran Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91) at 2×. The [controller replay](../../../site/scripts/test-settings-parity.mjs) used keyboard input, synthetic pen and composition events, Light with standard motion and Dark with reduced motion. [Before](before.json) uses the modules at `f5c04fff8`. The [updated replay](web.json) uses the same consumer fixture as the extracted Web package.

| Check | Before | After |
| --- | --- | --- |
| Unwanted open or close from a repeated Return | 36 | 0 |
| Shift-Tab at Profile | Focus reached the body or dialog | Done in all six runs |
| Tab at Done | The next target varied by engine | Profile in all six runs |
| Hide Done, disable previews and make the picker inert | Reverse traversal left the fields | Profile → strength → Profile in all six runs |
| Reopen after interrupted composition and type Shore | Uncommitted text remained and the summary still read Atlas | Atlas returned and all six edits reached the summary |

The 72 Tab steps include forward, reverse and conditional traversal. The Mac WebKit run used Option-Tab for full keyboard navigation. Nested dialogs, modified Tab, process-key events and active composition kept their keys. Speech evidence comes from the [separate Orca replay](../../web/access.json) on Linux with opaque controls. It covers Profile, Show previews and Pine on return.

## Two browser tabs

The [built Library](../../../site/src/pages/showcase/library.astro) ran [48 checkpoints](windows.json) against the [eight SwiftUI return states](../../interaction/library-settings-return/results.json) across both appearances and all three engines. WebKit used WebGPU. Chromium and Firefox used WebGL 2. The second tab opened Settings from its search field. Shift-Tab reached Done and Tab returned to Profile. A keyboard edit to atlas reached both tabs. Closing Settings returned to the second list, where typing z left three results. Explicitly refocusing search and typing k narrowed that list to Lake. After closing the tab, focus was on the opening link. The original tab still had Pine selected, a one-letter filter and the shared preference.

The browser uses tabs and a modal. The driver explicitly brings the remaining tab to the front. The [opaque replay](opaque.json) also covers 13 navigation and 13 preference states in both appearances, keyboard input, emulated taps, preview isolation and competing edits. At 1.5× in Light and 2× in Dark it records one common sequence after requiring both appearances to agree. Closing the last tab ends the session.

## Desktop regrade

The [grader](../../../scripts/verify-settings-parity.py) rechecks the recorded desktop runs. This round used archived desktop inputs and new browser interactions. The [13-state preference comparison](../../interaction/library-settings/results.json) includes 50% at rest, 75% under the pointer and 100% on release. In 12 desktop configurations, the median RGB in a 6 × 2 pt patch of the held lens differed from SwiftUI by at most 6 levels per channel. The sample excludes the rim. The separate [macOS 27.3.1 tracking study](../../interaction/apple-27/settings/README.md) verifies the AppKit background and editor after the drag.

| Target | Evidence and scope |
| --- | --- |
| macOS Metal | The [27.3.1 visible replay](../../macos/inspection/library/visible.json) matches all 42 paired accessibility checkpoints across two appearances, including Profile after the slider drag and Find after returning. The earlier 27.2.1 study sometimes reported window focus for editors. The follow-up records observations and digests. The [rapid-close images](../../interaction/library-settings-return/fast-close/macos/results.json) verify the 70 pt summary offset at 2×. SwiftUI reused its window handle after close. Glassloom created a new panel with the same preferences. Keyboard Navigation was off. |
| Linux software Vulkan | X11 and Wayland at 1× and 2× in [Light](../../interaction/library-settings-return/linux/light/results.json) and [Dark](../../interaction/library-settings-return/linux/dark/results.json) preserved each query. The [Orca records](../../interaction/library-speech/delivery/summary.json) include Profile, Place Library and Find places. The [rapid-close runs](../../interaction/library-settings-return/fast-close/README.md) used Debian 13.8 ARM64 in Docker with xdotool or wtype and AT-SPI. All eight sets of PNGs and observations are now available. Seven sets were recovered from the local build archive and regraded against their original hashes. |
| Windows | [Windows 11 ARM64 in UTM](../../windows/arm64/README.md) and [Server 2022](../../interaction/library-settings-access/windows/light/results.json) had 22 UI Automation checkpoints each at 96 DPI, including the tab sequence Profile → Show previews → Large → Glass strength → Profile. The [eight two-window returns](../../interaction/library-settings-return/windows/light/results.json) used Server 2022. The [ten rapid-close frames](../../windows/arm64/desktop/settings-fast-close/results.json) used the ARM64 guest. Both used injected input in Light. |

The rapid-close comparison covers 110 Glassloom frames across Mac, Linux and the Windows guest. It checks ownership, rendered edits, resizing, the first bare key after dismissal and explicit search re-entry. It measures settled frames. Native presentation timing, physical input, VoiceOver and Narrator speech, Windows dark and high-DPI Settings, document restoration after relaunch, extra panes and arbitrary custom focus orders remain open.

## Packaged Web controls

Two builds of `glassloom-137cb786eb5075ca` produced the same ZIP (SHA-256 `fc5a4ba3be1a2025f0b3cdedb9dc0f42a59f41a2a2047c1f2369043216f2e9c2`). All 84 checksum entries passed. Replaying Settings, button ownership and row actions from the extracted package produced byte-identical reports to the source runs. The tab search and keyboard modality tests also passed in all three browsers.

On the Apple M2 Max, [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 recovery checks across WebGPU and WebGL 2. These checks cover recovery and output correctness. They do not measure latency.

## Repeat

Run the [integration setup](../../../docs/integration.md) and install Playwright browsers. Use the repository root for these commands. For the live browser run serve the built site at `SITE_URL`. The module replay also accepts a directory of extracted Web modules as its first argument.

```sh
python3 scripts/verify-settings-parity.py
node site/scripts/check-apple-gpu.mjs evidence/verification/settings/package --validation-only
python3 -m unittest discover -s scripts -p test_settings_parity.py
node site/scripts/test-settings-parity.mjs > target/settings-focus.json
node site/scripts/test-library-windows.mjs --out target/settings-tabs.json
node site/scripts/test-library-windows.mjs --opaque --out target/settings-opaque.json
python3 scripts/verify-settings-parity.py --web target/settings-focus.json --windows target/settings-tabs.json --opaque target/settings-opaque.json
```
