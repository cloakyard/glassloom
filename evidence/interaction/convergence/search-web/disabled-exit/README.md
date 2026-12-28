# Leaving Search after it becomes disabled

On December 28, 2026 the [tablet regression test](../../../../../site/scripts/test-search-disabled-exit.mjs) exercised the packaged Coastline page on macOS 27.3.1 arm64. Playwright supplied an outside touch or Tab to a second input at 820 × 1180 CSS pixels, scale 2. Each gesture ran with normal and reduced motion in Chromium, Firefox and WebKit. Rendering used the opaque fallback.

The app sets `aria-disabled="true"` on the query after editing “Lake”. On `glassloom-701296aa32c85c62` focus left the field in every trial, but the editor stayed expanded and all destination tabs remained inert. The entry guard had blocked the transition back to the Search destination. The [baseline probe](before.jsonl) recorded the state on exit and reset with Escape between trials.

On `glassloom-9e7db5cce352ba29` all [12 exits](after.jsonl) restored the tabs once the editor settled. The test checks that the query survives, Tab preserves focus on the external input, disabled Search refuses re-entry and Route responds to touch. An empty focus value records no active element ID. No physical tablet, assistive input, glass pixels or SwiftUI timing comparison was verified here.

Run `node site/scripts/test-search-disabled-exit.mjs` from the repository root. Set `GLASSLOOM_WEB_PACKAGE` to an extracted Web package to skip the temporary build.
