# Drag direction when moves arrive together

Move 12 CSS pixels down, then finish horizontally. The earlier Web
handler could treat that vertical drag as a full row swipe when both
moves arrived in one pointer event. The revised handler uses the first
movement reaching 6 CSS pixels on either axis to lock direction.

| Synthetic touch on a mounted control | Separate moves, both versions | One packet, earlier | One packet, revised |
| --- | --- | --- | --- |
| Message row, finish near its left edge | No action | Archive ran once | No action |
| Split pane, finish 50 px right | Width stayed 100 px | Width changed to 150 px | Width stayed 100 px |

Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 agreed on macOS
27.3.1 (26C91). All 30 [regression strokes](../../../site/scripts/test-contact-axis.mjs)
passed per engine on the revised build. These include turns within and
between packets, fresh horizontal edits, malformed history, mouse and pen
input, a second touch and lost capture. Without usable history, the handler
can only use the dispatched move. Actual hardware sampling, browser
batching and scroll arbitration remain unverified by this test.

## Repeat

Run from the repository root with the site's Playwright browsers installed.
The revised build is `81ff2f53` (`glassloom-2358fa9536b692c5`). Substitute
`6c6ed62c` (`glassloom-70a0c6b2cd576106`) to reproduce the earlier failure
on the vertical-first row packet.

```sh
(
set -e
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git archive 81ff2f53 ports/web LICENSE shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work"
version=$(node "$work/ports/web/build.mjs" "$work/web")
cd site
WEB="$work/web/$version" node --input-type=module <<'JS'
import {chromium, firefox, webkit} from "playwright";
import {checkContactAxis} from "./scripts/test-contact-axis.mjs";
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true});
    await page.route("http://localhost/**", route => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/") return route.fulfill({contentType:"text/html",
        body:'<!doctype html><link rel="stylesheet" href="layout.css"><link rel="stylesheet" href="presentation.css"><body></body>'});
      return route.fulfill({path:process.env.WEB+path});
    });
    await page.goto("http://localhost/");
    await checkContactAxis(page, "/index.mjs");
    console.log(engine.name(), browser.version(), "passed");
  } finally { await browser.close(); }
}
JS
)
```
