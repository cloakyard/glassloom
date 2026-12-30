# Widening Search after its input becomes unavailable

A compact Search editor keeps Close available when its field loses focus. If a host disables the field before widening the pane, the [wide layout](../../../../ports/web/tab-search.mjs) can hide the last visible button for leaving Search. In the [previous package](before.jsonl) 42 sequences left the tab row inert. Six more returned the row but dropped keyboard focus when Close disappeared.

The [revised package](after.jsonl) returns to the selected Search destination at the layout change. Back takes focus only when Close held it and is disappearing. An outside editor keeps its own focus. The query “Lake”, selection range 1–3 and the host's lock survived all 48 interruptions. One touch on Map then selected it exactly once. In the six fieldset cases the host first re-enabled the entire fieldset.

| State before widening | Previous passes | Revised passes |
| --- | ---: | ---: |
| Hold Space on Close, then disable the input, hide its container or apply an ARIA lock | 0/18 | 18/18 |
| Disable, hide or make the focused input inert, or disable its fieldset | 0/24 | 24/24 |
| Move focus to the following text field, then disable Search | 0/6 | 6/6 |
| Keep a usable input, an ARIA-locked input that retained focus or a focused Close that stays visible | 18/18 | 18/18 |

## Replay

On December 30, 2026 the [browser test](../../../../site/scripts/test-search-focus-loss.mjs) used the packaged dock and editor on macOS 27.3.1 (26C91), Apple M2 Max. The baseline was `glassloom-55c7651390cb05ed` from `da25c30a4`. The revision was `glassloom-bbad8a9e43f6646a`.

Run `node site/scripts/test-search-focus-loss.mjs --split` with the site's Playwright browsers installed. To record a baseline, set `GLASSLOOM_WEB_PACKAGE` to the extracted Web distribution and append `--baseline`. The full [focus-loss suite](../README.md) includes the new assertions by default.

Playwright 1.66.1 drove headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 with keyboard input, programmatic focus and emulated touch taps. Only the pane widened from 402 to 820 CSS px inside an 820 × 1180 viewport at 2×. The test paired light appearance and left-to-right layout with standard motion, then dark appearance and right-to-left layout with reduced motion.

This checks Web focus, interaction and state transitions. It does not establish SwiftUI parity, physical touch behavior, screen reader output, visual fidelity or animation timing.
