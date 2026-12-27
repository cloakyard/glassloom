# Stepper repeat during late touch delivery

On macOS 27.3.1 (26C91), Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2
gave the same results for a number field with `touchRepeat: true`. The
[clock test](../../../site/scripts/test-stepper-clock.mjs) supplies synthetic
touch events and advances the timeout queue by hand. Times start at finger down.

| Trial | Earlier | Revised |
| --- | ---: | ---: |
| Down delivered at 250 ms, first deadline | 752 ms | 502 ms |
| Same delay in a scrolling panel | 902 ms | 652 ms |
| Cross from + to − at 220 ms, deliver both events at 502 ms | No edit at 502 ms | One decrement at 502 ms |
| Exit the face at 220 ms and return at 260 ms in one move packet | One unwanted step | No edit |
| Same exit in a scrolling panel | One unwanted step | No edit |

With the crossing delivered at 2,100 ms, the revised control made one
decrement on the first timer turn and the next at 2,602 ms. Cancellation
before that first turn made no edit. Crossing a disabled half and returning
at 700 ms, with delivery at 800 ms, resumed at 1,202 ms. Every edit paired
one `input` event with one `change` event.

The [standalone](../../interaction/apple-27/stepper/README.md) and
[scrolling](../../interaction/apple-27/handoff/README.md) SwiftUI simulator
trials informed the deadlines. These checks leave physical touch, live
browser scheduling and native scroll arbitration unverified.

## Repeat

The two source builds were `c904d302` (`glassloom-324e001594a64c72`) and
`bdbf6e4b` (`glassloom-82e38141c7a0f43c`). The earlier build fails the
first deadline check. All 11 revised trials passed in each engine.
Run the focused test from the repository root with the site's Playwright
browsers installed. Substitute `c904d302` for the earlier build.

```sh
(
set -e
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git archive bdbf6e4b ports/web LICENSE shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work"
version=$(node "$work/ports/web/build.mjs" "$work/web")
cd site
WEB="$work/web/$version" node --input-type=module <<'JS'
import {chromium, firefox, webkit} from "playwright";
import {checkStepperClock} from "./scripts/test-stepper-clock.mjs";
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true});
    await page.route("http://localhost/**", route => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/") return route.fulfill({contentType:"text/html",
        body:'<!doctype html><link rel="stylesheet" href="layout.css"><body></body>'});
      return route.fulfill({path:process.env.WEB+path});
    });
    await page.goto("http://localhost/");
    await checkStepperClock(page, "/index.mjs");
    console.log(engine.name(), browser.version(), "passed");
  } finally { await browser.close(); }
}
JS
)
```
