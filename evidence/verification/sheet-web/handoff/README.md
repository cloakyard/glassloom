# Web sheet gestures and full-screen covers

A swipe on the sheet body could scroll the content but could never change height. The [controller](../../../../ports/web/presentation.mjs) now shares pickup, resistance, release and cancellation between the grip and a fresh outward swipe at a scroll boundary. A pan already in progress stays with the browser. See the [integration guide](../../../../ports/web/README.md#swipe-a-row-and-resize-a-sheet).

## Reference and test conditions

The [SwiftUI catalog](../../../../reference/catalog/GesturePage.swift) and [XCTest](../../../../reference/catalog/CatalogTests.swift) used simulated touch on [iPhone 17](../../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../../interaction/apple-27/catalog/0.3/sequence/iPad.json) with iOS and iPadOS 27.3 (24C64). In each appearance, `testPanels` pulled Details down 42 pt and released, dragged up by 55% of the window, closed the expanded sheet and opened and closed a map. The [eight measured SwiftUI images](../../sheet-parity/README.md) provide the settled sheet edges. The Web test uses visible heights of 302 and 812 CSS px on the phone and 280 and 1128 on the tablet.

The [replay](../../../../site/scripts/test-detent-handoff.mjs) ran on December 29, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91). Each build has 24 profiles across headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2, phone (402 × 874 at 3×) and tablet (820 × 1180 at 2×), light and dark appearances, standard and reduced motion. Each JSON line holds one profile. All engines received scripted touch, pointer, keyboard and wheel events, plus browser-routed clicks, Page Down, wheel and Escape. Chromium also routed emulated touch through the browser in the four standard-motion profiles and reported focused accessibility nodes.

## Results

| Observation | [Before](before.jsonl) at `6b78c47cf` | [After](after.jsonl) at `52ca78f10` |
| --- | ---: | ---: |
| New upward swipe from bottom expanded the sheet once | 0/24 | 24/24 |
| Browser pan scrolled the body, then a new touch at the bottom expanded the sheet | 0/4 | 4/4 |
| Full-screen cover filled the viewport and received all four corner hits | 24/24 | 24/24 |
| Browser Page Down and wheel changed the sheet under the cover | 24/24 | 0/24 |
| Vetoed or disabled close dismissed the cover | 48/48 | 0/48 |
| Disabled grip accepted End | 24/24 | 0/24 |
| Extra detent changes on vetoed, nested, editor, modified or disabled wheel input | 120 | 0 |
| Writes to the two accessible value attributes over 1,464 grip moves | 2,928 | 792 |

**Touch.** A 42 px pull moved the top edge 30.55 px with standard motion and zero with reduced motion. On release, all four edges settled within 0.667 CSS px of SwiftUI in both positions. Halfway through expansion the sheet followed within 0.02 px of the finger. Reversing a 400 px drag to 70 px returned to 70 px, and cancellation restored the committed height. Catching a moving sheet at 35 ms and pulling 12 px moved the edge 12–12.01 px. The 18 cases per profile cover pan direction, short taps, editors, buttons, nested scrolling, contact changes, noncancellable events, keyboard and wheel takeover, a resize, hidden or moved content, a disabled grip and a new modal.

**Modal input.** The Web fixture nests the map in a sheet to test event routing. With the smaller sheet covered, browser Page Down used to scroll it 180 or 202 px and the wheel expanded it. With the larger sheet covered, scripted Page Down used to scroll it 712 or 1,028 px and the reverse wheel collapsed it. Both heights now remain unchanged with zero background scrolling. The cover takes focus, blocks a background focus attempt and returns focus to Show map. Escape from the sheet returns to Show sheet. Chromium reported the Sheet height slider at both stops followed by the Close map and Show map buttons. Closing the cover at 40 ms left no active animation. Reduced motion skipped the slide and return.

**Motion and work.** For each 400 ms detent return and cover entry, we paused the Web Animation and inspected its layout at 25 points on a 60 Hz timeline and 49 points at 120 Hz. Over 1,776 layout samples, the largest start error was 0.011 px and the end error was zero. Both rates agreed at 100 ms. Peak overshoot was 3.083 px for sheets and 9.086 px for covers. A mutation observer on the grip counted 73% fewer value attribute writes during quarter-pixel moves. The painted edge still uses fractional heights.

The native actions establish settled sheet placement and map presentation and dismissal. Browser handling of nested covers, interruption, body scrolling and accessibility are additional checks. Physical touch, mobile Safari, trackpads, a software keyboard, spoken feedback, cover optics, native interruption timing and delivered frame rates remain unverified.

## Repeat

Install the site dependencies and Playwright browsers, then run from the repository root. To test an extracted Web ZIP, pass its versioned module directory as the first argument. The last command records the older behavior without enforcing the new assertions.

```sh
node site/scripts/test-detent-handoff.mjs
python3 scripts/verify-sheet-parity.py --check-recorded
previous=$(mktemp -d)
git archive 6b78c47cf ports/web | tar -x -C "$previous"
node site/scripts/test-detent-handoff.mjs "$previous/ports/web" --before
```
