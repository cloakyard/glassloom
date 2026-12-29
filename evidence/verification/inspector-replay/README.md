# Web inspector sizing and input

A quick resize followed by an arrow key used to save a different inspector width from the one on screen. The [inspector](../../../ports/web/navigation.mjs) now shares [content box measurement](../../../ports/web/panes.mjs) with split panes. A new command can measure immediately. Drag previews reuse the measured width until the host changes.

All twelve combinations of browser, appearance and direction gave the same results in the [replay](../../../site/scripts/test-inspector-replay.mjs).

| Action | [Before](before.json) | [After](after.json) |
| --- | --- | --- |
| Shrink the host to 380 CSS px, then narrow the panel by one 8 px step before the browser reports the resize | 220 visible, 248 saved | 212 visible and saved |
| Fit a 256 px preference in a padded host with 370.5 px of content | Main column shrank to 127.5 | Main kept 160, panel took 210.5 |
| Increase the padding before submitting a draft width of 204 | Saved 204 despite the new 194.5 limit | Kept 256 as the preference and showed 194.5 |
| Reduce content to 323.75 px, just below the 324 px minimum for both columns | Two columns, field focused | One full-width panel, Done focused |
| Click Details while disabled or after a host veto, or click disabled Done | All three changed the panel | All three left it alone |
| Dispatch a repeated Enter to each button after focus transfer | Both events allowed activation | Both prevented repeat activation |
| Start 19 px either side of the grip center on a coarse pointer device | Both missed | Both reached the divider |
| Deliver 60 preview moves and cancel | 60 extra root width reads | Zero extra root width reads |

The last row counts reads of the root’s `clientWidth` and computed style between pointer down and cancellation. Both versions produced all 60 previews and returned to 200 px without a commit. The contact owner still checks the container rectangle for displacement. This measures a specific source of layout work. It does not establish a frame rate.

## Reference and coverage

On December 29, 2026 the test used macOS 27.3.1 (26C91) on an Apple M2 Max with Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. The [Light](../../interaction/scroll-bars/standard/matched/light/frames.json) and [Dark](../../interaction/scroll-bars/standard/matched/dark/frames.json) SwiftUI references used programmatic presentation on macOS at 2× with standard motion, contrast and transparency. In the 720 × 400 pt region the viewport and inspector measured 520 and 200 pt. Dismissal restored all 720 pt. Browser geometry at 2× matched exactly. The right-to-left cases mirrored the horizontal coordinates and requested reduced motion. The native reference covers these dimensions in left-to-right layout. The other checks exercise browser behavior.

- Each browser used scripted taps, mouse and keyboard input. A drag reached 280 px, reversed to 236 and was interrupted by a 320 px host. Done took focus. Releasing and widening restored 200 px with the draft and selection intact. Dismissing a second compact presentation returned focus to Details. The same-task changes and pen budget use synthetic events.
- Chromium also routed touch through the browser. A grab 18 px off center previewed 240, 280, 164 and 228 px and committed 228 once. A second finger cancelled the next drag. Chromium’s accessibility tree exposed the focused separator at 200 and 222.5 px with a 164–280 range. It dropped the separator and exposed focus on Done in compact mode and Details after dismissal.
- The [hosted palette](../../../site/src/pages/showcase/scroll-bars.astro) reserves 22 px inside each side of the panel for the grip and a possible overlay scrollbar. The [24 hit checks](clearance.json) used the opaque fallback, both directions, both width limits and 100% and 200% text. The center target expanded from 24 × 44 to 44 × 44 CSS px. The painted grip stayed 4 px wide. Both ends of the adjacent slider remained reachable.
- The three engines also passed the hosted pane persistence, divider interruption, split workspace, Field Notes and pinned palette replays. The [persistence check](../../../site/scripts/test-pane-persistence.mjs) compares equal shares with both rendered panes and the fractional content width. At a 740 px window, integer `clientWidth` had incorrectly predicted 342.5 px instead of 342.594.

The [earlier Orca run](../../web/inspector-access.json) includes a numeric alternative for exact sizes. Direct WebKitGTK splitter announcements, live screen reader output after these changes, physical touch, mobile native inspector placement and presentation latency remain unverified.

## Reproduce

Use the repository’s site dependencies and installed Playwright engines. Run from the root. The source and emitted `glassloom-e1819de68c1c0fd7` reports matched byte for byte.

```sh
out=$(mktemp -d)
mkdir "$out/base"
git archive 9bea5f7ac ports/web | tar -x -C "$out/base"
node site/scripts/test-inspector-replay.mjs "$out/base/ports/web" --before > "$out/before.json"
node site/scripts/test-inspector-replay.mjs > "$out/after.json"
node ports/web/build.mjs "$out/web"
node site/scripts/test-inspector-replay.mjs "$out/web"/glassloom-* > "$out/built.json"
cmp "$out/after.json" "$out/built.json"
```

With the built site served locally, set `SITE_URL` to its loopback origin and run these checks.

```sh
node site/scripts/test-inspector-clearance.mjs
node site/scripts/test-pane-persistence.mjs
```
