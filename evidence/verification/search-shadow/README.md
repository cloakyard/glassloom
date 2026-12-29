# Tablet Search inside Web components

A tap in the active Search field could return the tablet dock to its selected state, interrupting text entry. Tapping Close could also leave Search selected. Closed shadow roots hide the field and its siblings from the document’s pointer event path. The [dock](../../../ports/web/tab-search.mjs) now checks the target within each enclosing tree. A tap inside the editor keeps it active. Taps elsewhere in the component or page still expose the destinations.

| Check | [Previous Web package](before.jsonl) | [Updated Web package](after.jsonl) |
| --- | ---: | ---: |
| Tap and click inside Search with no focus loss, closed and nested roots | 0/12 | 12/12 |
| Close returns directly to tabs, closed and nested roots | 0/12 | 12/12 |
| Both checks in the regular document and an open root | 12/12 | 12/12 |
| Total unintended blur events during the 24 tap and click pairs | 18 | 0 |

The [replay](../../../site/scripts/test-search-shadow.mjs) mounts the shipped dock and Search controllers with direct focus and the tablet Close button enabled. Return opens Search. After typing “Lake”, a touch tap and a mouse click land in the field. The log captures stage changes and counts every blur before Close. An open root inside a closed host exercises the nested case.

The revised package also checks non-focusable content inside the component and a sibling in the enclosing shadow tree. A click on an outside input gives it focus. Arrow navigation then commits Map once and keeps the query. In eight Chromium cases the accessibility tree reports the focused searchbox named “Search places” with value “Lake”, followed by the focused and selected Map tab. The [disabled Search replay](../../../site/scripts/test-search-disabled-exit.mjs) passed [12 keyboard and touch exits](disabled.jsonl) in the packaged Explore app with rendering disabled.

## Environment and limits

Playwright ran headlessly on macOS 27.3.1 (26C91) in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 at 820 × 1180 CSS px. The earlier module was `glassloom-08945b6ecbdc42c4`. The updated local Web build was `glassloom-5aa917d1fce7e743`. The keyboard, mouse and emulated touch checks paired normal motion with left-to-right layout and reduced motion with right-to-left layout. Firefox and WebKit checks use DOM focus and application state. Screen reader speech, hardware input, mobile software keyboards and a matched SwiftUI comparison remain unverified.

Run from the repository root with the site’s Playwright dependencies installed. Set `PACKAGE_DIR` to the extracted Web package directory containing the versioned module and `explore.html`.

```sh
node site/scripts/test-search-shadow.mjs "$PACKAGE_DIR"
GLASSLOOM_WEB_PACKAGE="$PACKAGE_DIR" node site/scripts/test-search-disabled-exit.mjs
```

Use `--baseline` after the directory argument of the first command to record the earlier Search transitions without requiring the fix.
