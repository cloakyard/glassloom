# Search after a touch and a held Space

The [browser test](../../../../../site/scripts/test-search-modality.mjs) taps Search, presses Escape and immediately holds Space for 180 ms. It checks the selected destination, query, focus, ordered stage changes and click events in the packaged Coastline page. Each viewport runs twice with ordinary motion and once with reduced motion. The browser runs on its own clock.

The earlier `glassloom-ce8d5e4c4f8d543e` build missed all ten Chromium attempts in a separate five-repeat probe at each width. The button kept focus. Its native `:active` state cleared during the hold and no click followed keyup. The regression test also caught the earlier page reopening when a stale compatibility click arrived after dismissal.

On `glassloom-fddb01f7b9b04c35`, all [18 trials](samples.json) selected Search exactly once and moved focus to Back to tabs. Recovery waits for the next animation frame and requires an observed loss of `:active` on the same focused button. A native click cancels recovery. Glassloom invokes the Search action directly when needed and dispatches no synthetic button click.

| Browser on macOS 27.3.1 arm64 | Native keyboard clicks | Recovered actions | Touch release to Space down |
| --- | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 0 | 6 | 19–37 ms |
| Firefox 162.0.1 | 6 | 0 | 3–5 ms |
| WebKit 27.2 | 6 | 0 | 3–4 ms |

In the samples, `gap` is the rounded difference between browser event timestamps in ms. `held` and `released` are the button’s `:active` state at the first animation frame after keydown and during keyup. Firefox reported false at both points and still delivered a native click. These measurements cover event delivery. They do not measure presentation latency.

Playwright supplied touch input and keyboard events at 402 × 874 and 820 × 1180 CSS px with glass rendering disabled. The test separately injects delayed touch and mouse click events after dismissal, and a mouse click during a hold. It checks prevented keyup, disabled Search, repeated keydown, Escape during a Back press, typing a space in the field and returning to the Route tab with Lake Cove preserved. Physical touch, hardware keyboards, assistive input and the frequency of delayed clicks on mobile devices remain unverified.

## Keyboard interruption during a tablet hold

On the 820 × 1180 layout, the test starts on Route with “Lake Cove” in the field. It opens Search, holds Guide for 60 ms while Back to tabs has focus, presses a key and then lifts the contact. On `glassloom-fddb01f7b9b04c35`, pressing Space returned to Route but lifting the contact selected Guide in all three browsers. In Chromium, a compatibility mouse event also moved focus after Escape or Tab.

On `glassloom-ba4d20d544de8c85`, all 24 interruptions passed across the same three browsers with ordinary and reduced motion. Each trial checks the keyboard decision both before and after lifting the contact and again once the grip clears. The original 18 rapid Space trials also passed on this build.

| Key | Result after release |
| --- | --- |
| Space or Enter | Route remains selected, focus returns to Search and the moving marker targets Route. |
| Escape | Search remains selected with focus on Back to tabs. |
| Tab | Find places retains focus and the original query. |

Chromium’s DevTools Protocol supplied trusted touch events, including the browser’s own compatibility handling. Firefox and WebKit received scripted touch pointer events. All three used Playwright keyboard input. These checks establish focus, selection and the marker’s target. A physical tablet replay and the visible trajectory during interruption remain open.

## Keyboard selection and input methods

On December 28, 2026, we compared `glassloom-61dd266cb5feb6af` and `glassloom-9b09da47bfd03c5b` in the three browsers above on macOS 27.3.1. We used Playwright keyboard input and simulated input method events with normal and reduced motion. Rendering used the opaque fallback.

| Action | Earlier build | Revised build |
| --- | --- | --- |
| Press Enter on a focused result at either width | Focus fell to the document body in 12/12 trials. | Search regained focus in 12/12. |
| Prevent ArrowRight on a wide tab before the dock receives it | Search closed and the tab changed in 6/6. | Search and the destination stayed selected in 6/6. |
| Deliver End with input method key code 229 on a wide tab | Search closed and the tab changed in 6/6. | Search and the destination stayed selected in 6/6. |

The [regression test](../../../../../site/scripts/test-search-modality.mjs) also sends Home during composition, ends composition and checks a fresh right and left arrow sequence. All six wide runs preserved Route through composition, navigated to Saved and returned focus to Route. VoiceOver, physical keyboards and system input methods remain unverified.

Run from the repository root after installing the site’s Playwright browsers. Omit the environment variable for a temporary build from source.

```sh
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-search-modality.mjs
```
