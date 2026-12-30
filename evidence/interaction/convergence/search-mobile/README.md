# Search in the packaged Web example

These captures used `glassloom-f187e78f1b108bb0` from the ZIP with SHA-256 starting `c590a292fd51`. The reports include the exact hashes of `explore.html` and `explore.mjs`. They cover the [neutral light appearance](../search-web/README.md#search-material-on-a-matched-background), portrait touch and software keyboards. Hardware Tab navigation, high contrast and split views need separate checks on devices.

The [XCTest](../../../../reference/search-web/SearchWebTests.swift) opens `explore.html` in a full-screen WKWebView on a disposable simulator. It uses the WebKit accessibility tree to tap Search and then Find places, waits for the software keyboard, dismisses its first-use introduction if present, types `77` and checks for the empty result. The iPhone test taps Close. The iPad test taps the background, verifies that Search retains the query with the keyboard closed, reopens the field and taps the background again before using Back to tabs. Both paths must restore the Search button and dismiss the field and keyboard.

A separate `testSubmit` launches a fresh copy of the app on North Pier, types `Lake` and taps the software keyboard’s Search key. It checks that the list filters to Lake Cove, the keyboard and field disappear, and the destination reads Lake Cove in Lake district. This guards against the same Return key reopening Search when focus returns to the dock. Each report records the destination under `submitted`, separately from the eleven captured states.

## Search after motion refinements

The [December 30 recheck](compact/interruptions/README.md) compares 49 rectangles across 11 states and grades the opening and returned Search pixels separately. Both simulators passed on `glassloom-a76b965ed64a379d`. One earlier phone launch caught an opaque face and kept matching geometry. The profiler still measured over a second of WebGL linking on each fresh simulator.

## Compact Search contrast and keyboard return

On December 28, 2026, Xcode 27.3 (27C47) on macOS 27.3.1 ran `Glassloom-Web-dev-abd460e5f2b9.zip` in portrait WKWebView. Both the [iPhone 17](compact/phone.json) and [iPad A16](compact/pad.json) on iOS and iPadOS 27.3 (24C64) passed expansion and software keyboard submission using XCTest touch. Both reached **Lake Cove**. All 25 phone and 24 tablet accessibility rectangles across 11 states matched the [previous phone](caps/phone.json) and [tablet](caps/pad.json) reports. Both passed the [SwiftUI geometry checks](../../../../scripts/check-webkit-search), including the keyboard accessory adjustment. The two reports record the HTML and script hashes from the extracted ZIP.

**The first [phone row](compact/phone.webp) showed the opaque fallback.** The four later rows showed glass. The first [previous phone row](caps/phone.webp) had already shown glass. The comparison below uses the returned tabs for Guide so that both samples have the landscape behind the selection. Across the six [tablet rows](compact/pad.webp) the only changed pixels from the [previous tablet](caps/pad.webp) were the blinking insertion point in the editing and typed rows, each 4 × 42 pixels.

| Light appearance on the phone | Earlier contrast | Revised contrast |
| --- | ---: | ---: |
| Guide after returning to tabs | 5.82 | 8.06 |
| Find places after selecting Search | 5.34 | 8.81 |
| Find places above the keyboard | 5.15 | 8.39 |
| Typed 77 | 9.21 | 9.21 |

The [phone strip](compact/phone.webp) preserves each 96 pt row at 3×. These readings use the [browser probe’s luminance calculation](../search-web/dark-contrast/phone/README.md) on the screenshot RGB. Each row uses coordinates from its top left, in points. For Guide, sample the 11th darkest pixel in a 40 × 16 pt box centered at (72, 67) and the median of a 4 × 8 pt band at (49, 66). The other boxes measure 82 × 16 at (170, 52), 80 × 16 at (92, 52) and 16 × 16 at (57, 52). Each uses a 20 × 2 pt band 12 pt below its center. All exported strips matched the unscaled PNG crops. These are settled light samples on the bundled landscape. They cannot establish first glass latency, physical touch behavior or accessibility conformance.

## Search after the tab end and keyboard fixes

Xcode 27.3 on macOS 27.3.1 ran the extracted `Glassloom-Web-dev-eefaa306098e.zip` on December 28, 2026. In portrait WKWebView the [iPhone 17](caps/phone.json) passed five states and the [iPad A16](caps/pad.json) passed six on iOS and iPadOS 27.3 simulators. XCTest sent taps, typed into the expanded field, checked dismissal and submitted Lake Cove with the software keyboard in a fresh process on each device.

The [same extracted ZIP](../../../web/hardware/coast/raised/README.md) passed 2,000 first-frame comparisons after orientation, panel, tab and page changes on an Apple M2 Max.

Compare the light [phone strip](caps/phone.webp) and [tablet strip](caps/pad.webp) with the [separate comparison of held tab ends](../search-web/tablet/drag/presented/caps/README.md). These strips use the distributed landscape, labels and colors. They show settled states. Physical input and system screen reader behavior remain open.

## Search after the reversal change

The [iPhone 17](turn/phone.json) and [iPad A16](turn/pad.json) on iOS and iPadOS 27.3 passed expansion and submission from the software keyboard in portrait WKWebView. Both submitted Lake Cove. All 49 settled accessibility rectangles in 11 states matched the preceding build. Xcode 27.3 ran the packaged page from `glassloom-92b4eda1a504fc45` on macOS 27.3.1. For the moving lens see the [timed drag comparison](../search-web/tablet/drag/timed/README.md).

## Search after the hold and drag changes

Xcode 27.3 on macOS 27.3.1 ran the packaged page from `glassloom-7bc8dc7574fb4452` on an [iPhone 17](hold/phone.json) and an [iPad A16](hold/pad.json) with iOS and iPadOS 27.3. Both portrait WKWebView hosts submitted Lake Cove from the software keyboard. The 25 phone and 24 tablet accessibility rectangles across 11 states matched the prior build. These checks cover settled layouts. The [continuous turn comparison](../search-web/tablet/drag/README.md) uses separate native and browser inputs.

An earlier iPhone run on `glassloom-577840400288fb5c` timed out waiting for the first-use keyboard introduction to close within four seconds of tapping Continue. Submission passed on that run. Both tests passed on a fresh simulator with the same build and timeout, then again on the build above.

## Search after the tablet width change

The [iPhone 17](transit/phone.json) and [iPad A16](transit/pad.json) each passed expansion and software keyboard submission in portrait WKWebView on 27.3, using Xcode 27.3 on macOS 27.3.1. Both submitted Lake Cove. All 49 settled rectangles in 11 states matched the preceding build. On `glassloom-8bb8b2bd99fa8b2d` both first stills showed live glass. The earlier phone launch showed the fallback, so repeat cold launches before drawing a conclusion. The remaining crop differences were confined to blinking insertion carets.

## Touch onset recheck

The [iPhone 17](onset/phone.json) and [iPad A16](onset/pad.json) simulators passed the expansion and submission tests with `glassloom-ee23b82b94815bfd` in portrait WKWebView on iOS and iPadOS 27.3. All 49 accessibility rectangles across 11 settled states matched the earlier [phone](back/phone.json) and [tablet](back/pad.json) reports. Both software keyboards submitted **Lake Cove**.

The first phone still showed the opaque fallback again. Live glass was visible when Search opened. The tablet started with live glass. Apart from blinking insertion carets, all crops matched the earlier [phone](close/phone.webp) and [tablet](close/pad.webp) captures pixel for pixel. These stills check settled layout. The [first 80 ms of pressure](../search-web/onset/README.md) were tested separately in desktop browsers on a controlled clock.

## Touch and keyboard rechecks

The expansion and submission tests passed on `glassloom-0e13aa3f48e8caa2` and `glassloom-ba4d20d544de8c85` in portrait WKWebView on iPhone 17 and iPad A16 simulators running 27.3. Each build matched all 49 rectangles across 11 settled states in the [phone](back/phone.json) and [tablet](back/pad.json) baselines. Both software keyboards submitted **Lake Cove**.

The first still on each device showed live glass in both runs. The preceding `glassloom-fddb01f7b9b04c35` run showed an opaque phone dock on cold launch. Outside the blinking insertion carets, the five phone crops matched the [earlier phone capture](handoff/phone.webp) and the six tablet crops matched the [earlier tablet capture](close/pad.webp) pixel for pixel. The selected Guide label retains its fine outline. Its weight still needs a matched SwiftUI comparison.

The [rapid switch to Space and interrupted tablet holds](../search-web/modality/README.md) ran separately in desktop browsers. The [independent Back pressure replay](../search-apple/back/phone/repeats/README.md) produced the same mean radius error of 0.390 CSS px across 77 samples on both builds. Physical input, first-frame rendering time and motion between screenshots remain unverified by this simulator replay.

## Settled recheck after Back

With the [revised rebound](../search-web/README.md#back-before-editing), WKWebView on the iPhone 17 and iPad A16 simulators running 27.3 matched all 49 earlier rectangles in 11 settled states. The [phone](back/phone.json) and [tablet](back/pad.json) reports include the module name and page checksums. The system Search key submitted “Lake Cove” in both trials. These captures check settled layout and keyboard operation. They do not sample the rebound itself.

## Return from editing

The December 28 recording compares the prior preview (`glassloom-9073601a6dee7105`) and the current build (`glassloom-c7d326642df4b8ab`). Both ran in a WKWebView on disposable iPhone 17 simulators at 3×, light portrait, iOS 27.3, Xcode 27.3 (27C47), macOS 27.3.1 on M2 Max. The [phone](close/phone.webp) and [iPad A16](close/pad.webp) repeated the [five](close/phone.json) and [six](close/pad.json) settled states from the previous build. All 11 accessibility snapshots matched and both software keyboards submitted **Lake** to open Lake Cove. The tablet used iPadOS 27.3 at 2×. The phone’s first still used opaque controls. The tablet’s first still showed the translucent toolbar.

After typing **77**, XCTest tapped Close. On the left, Route and its map crossed the outgoing query. On the right the labels stay within the returning tab row. The field keeps an 8 px gap once the labels appear. Parts of the trailing tab still emerge at the edge of the row. The fading Close face briefly meets the magnifier. The [sample times](close/times.json) differ between takes.

![Previous WebKit release on the left and updated release on the right](close/comparison.png)

| Measured event | [Before](close/before/trace.csv) | [After](close/after/trace.csv) | [SwiftUI](../search-apple/close/README.md) |
| --- | ---: | ---: | ---: |
| Close x at 108.3 ms | 366.83 pt | 358.83 pt | 356.83–357.50 pt |
| Fraction of vertical return at 108.3 ms | 72.5% | 75.7% | 61.9% |
| Close halfway down | 72.0 ms | 63.7 ms | 91–95 ms |
| Keyboard halfway down | 69.1 ms | 65.3 ms | 72–86 ms |

**Horizontal travel improved. Vertical timing moved farther from SwiftUI.** WebKit pans the page with the keyboard. The [controlled overlay test](../search-web/README.md#closing-above-an-overlay-keyboard) covers the offset supplied by Glassloom separately. Close had a visible radius around 24 pt at release in both short WebKit taps, compared with 33 pt on SwiftUI. A separate exploratory 200 ms press reached about 32 pt on an intermediate Web build. Hold duration, release timing and hardware input need paired measurements.

Zero is the last frame before the accessory crosses y = 479 pt. We normalize the WebKit mark from y = 446 to 822 and the accessory from y = 478 to 874. SwiftUI starts at y = 514 and 546 respectively. The table uses linear interpolation between adjacent timestamps. The two movies contribute 35 and 43 samples. Missing mark coordinates mean the × could no longer be isolated. The upper rim is measured only before departure. The grayscale crops mask the keyboard and follow the bar. These are two simulator taps under variable host load.

### Before the modules load

The first two rows show the first visible app frame and the last frame before the app finishes attaching its controls. The next two show the opaque dock. The final two show the first recorded refraction and the following sample. The same buttons now draw a read-only row while the modules load. The [delayed module test](../../../../site/scripts/test-coast-startup.mjs) pauses the app, checks text, hit testing and focus in both layouts and appearances, and verifies the Search button stays in place on activation. All 12 combinations passed on Chromium 161, Firefox 162 and WebKit 27.2 with emulated touch and glass disabled.

![Loading sequence before on the left and with the static dock on the right](launch/startup.png)

Across the two app launches in each movie, the old unstyled controls matched 12 of 967 frames before and 0 of 935 after. The [startup scan](../../../../scripts/check-webkit-startup.py) takes a 402 × 80 grayscale crop at y = 782, then matches the first 155 × 75 pixels to the old raw controls with mean absolute error under 10 out of 255. The [first recorded refraction](launch/startup.csv) occurred 1,765 ms after the first visible app frame before and 2,063 ms after the change. Large frame gaps and variable startup load limit this comparison. GPU readiness requires separate instrumentation.

### Reproduce the movie comparison

The [Close verifier](../../../../scripts/check-webkit-close.py) recomputes both traces and the contact sheet from the saved samples with Python, NumPy and Pillow. Pass `--json` to print [machine-readable timings](close/timing.json) for both WebKit movies and the two SwiftUI reference takes. Missing measurements produce `null` when no adjacent pair brackets the requested value. For new simulator recordings, use extracted package directories and fresh output paths on a Mac with FFmpeg, XcodeGen and the 27.3 simulator installed.

```sh
python3 scripts/check-webkit-close.py evidence/interaction/convergence/search-mobile/close --json
python3 scripts/check-webkit-search --record-video "$OLD_PACKAGE" iPhone-17 target/phone-old
python3 scripts/check-webkit-search --record-video "$NEW_PACKAGE" iPhone-17 target/phone-new
python3 scripts/check-webkit-close.py target/close-check --capture target/phone-old target/phone-new
python3 scripts/check-webkit-search "$NEW_PACKAGE" iPad-A16 target/pad-new
```

The startup verifier compares the exact frames and presentation timestamps from the original local recordings. For a new take, locate the first visible app, opaque and refracted frames again and retain their neighboring frames. Use the original movies to recheck the recorded sheet with `python3 scripts/check-webkit-startup.py evidence/interaction/convergence/search-mobile/launch "$OLD_RUN" "$NEW_RUN"`.

## Search handoff replay

After the press and release changes, the extracted ZIP `483caf580053` (`glassloom-9073601a6dee7105`) passed the same two XCTest paths on each simulator. The 11 accessibility snapshots matched the previous positions and both software keyboards submitted Lake to open Lake Cove. The tests used the same host, runtimes and light portrait appearance as the original captures.

| Simulator | Captures | Observations |
| --- | --- | --- |
| iPhone 17 | [Five states](handoff/phone.webp) · [bounds](handoff/phone.json) | The first capture showed live glass. The 330 × 48 pt field at (8, 422) left 8 pt above the WebKit accessory. Close restored the tabs. |
| iPad A16 | [Six states](handoff/pad.webp) · [bounds](handoff/pad.json) | The first capture showed the opaque fallback. The later rows show glass. Tapping outside the 280 × 44 pt field dismissed the keyboard and preserved the query for reopening. |

These captures show settled controls. The [browser pressure replay](../search-web/README.md#holding-reversing-and-changing-input) measures the first steps on a controlled clock. Recording physical touch through the transition and measuring the first displayed glass frame remain open.

## iPhone 17, iOS 27.3

The [full editing screen](phone-typed.webp), [control crops](phone.webp) and [accessibility frames](phone.json) cover a 402 × 874 pt viewport at 3×. The five rows show the initial dock, selection, focus, typing and return in order. This run showed refraction in the first capture. An [earlier cold start](phone-cold.webp) on `glassloom-92316ea0eb41334b` showed an opaque dock until the next capture. The [startup trace](startup/README.md) recorded 2,391 ms before WebGL 2 became live on a fresh simulator and 358 ms on relaunch. An 800 ms pause can capture the fallback.

| Element | Web bounds in pt | SwiftUI bounds in pt |
| --- | --- | --- |
| Search | (319, 791) 62 × 62 | (319, 791) 62 × 62 |
| Selected field | (88, 798) 286 × 48 | (88, 798) 286 × 48 |
| Focused field | (8, 422) 330 × 48 | (8, 490) 330 × 48 |
| Close | (346, 422) 48 × 48 | (346, 490) 48 × 48 |

The field now leaves **8 pt above the keyboard accessory**, down from 28 pt. WebKit inserts a 68 pt accessory area from y = 478 to 546, with a 48 pt toolbar inside it. The Web field and Close consequently sit 68 pt higher than their SwiftUI counterparts. The top of the keyboard keys is at y = 590 on both. The empty result is visible at y = 136. An earlier run put it at y = −260 when WebKit scrolled the page. XCTest now checks that this message stays within the screen and above the keys.

The [viewport readings](phone-viewport.json) came from diagnostic copies of the earlier package, first unmodified apart from measurement, then with the dock correction. A script recorded client rectangles on viewport resize and scroll and read safe-area padding from a hidden element. WebKit kept the document height at 874 and the top and bottom safe areas at 62 and 34. It shrank the visible height to 478 and panned the page by 396. Client rectangles already reflected that pan. The dock now accounts for the difference between `visualViewport.offsetTop` and `visualViewport.pageTop - scrollY`. The example applies the correction through its bottom inset. A transform alone made the Close accessibility frame 20 pt taller than its visible circle.

## iPad A16, iPadOS 27.3

The [control crops](pad.webp) and [accessibility frames](pad.json) show the initial tabs, Search selection, focus, typing, outside tap and return in order at 820 × 1180 pt and 2×. The central Search button now sits inside the tab group with a 49 × 44 pt hit area centered at (531.5, 54). The trailing Search control has a 44 × 44 pt hit area centered at (788, 54). SwiftUI reports 49 × 36 pt and 36 × 36 pt respectively when selected. Both [WebKit](pad-typed.webp) and SwiftUI place the focused field at (530, 32) with a 280 × 44 pt frame and no adjacent Close button.

The first row shows the opaque fallback. The following five rows show live glass. An [earlier iPad capture](pad-cold.webp) with `explore.html` hash starting `caacd0432b04` also showed an opaque dock on first appearance. The measured bounds and software keyboard submission were identical across the two runs. A consistently translucent first frame remains unverified.

An [earlier outside tap](pad-before.webp) on build `glassloom-5a7072eb57612281` collapsed the field but left the keyboard open. After the explicit blur, the [same tap](pad-outside.webp) restored the tabs and dismissed the keyboard. The query survived. Tapping the field again brought back the keyboard. A second outside tap followed by the central Back to tabs control restored the original state. The SwiftUI fixture used the previous destination tab for its final tap.

## Reproduce

The captures used macOS 27.3.1, Xcode 27.3 (27C47), XcodeGen, simulator runtime 27.3 (24C64), Python 3 with Pillow and WebP support, and the generated Web package. Run these commands from the repository root with a fresh output path for each run.

```sh
python3 scripts/check-webkit-search path/to/extracted-web iPhone-17 target/search-web-phone
python3 scripts/check-webkit-search path/to/extracted-web iPad-A16 target/search-web-pad
```

Each run binds a loopback-only HTTP server, builds the host and tests in a temporary directory and removes the build and simulator afterward. The output retains full screenshots, a lossless strip of 96-point crops at device scale, geometry, package identifiers and the XCTest log. Coordinates are in points from the top left. Keyboard bounds cover the keys and exclude the accessory bars.

The [grader](../../../../scripts/check-webkit-search) compares selected bounds against the [SwiftUI captures](../search-apple/README.md) within one point. On iPhone it checks the Search button, selected field, focused field and Close. For the last two it adjusts the expected vertical position using the measured toolbar container and keyboard bounds. On iPad it checks the central Search position and width, the trailing icon center and focused field bounds. The Web checks cover portrait states in light appearance with simulator input. Motion timing, physical touch, Safari browser chrome, dark appearance, reduced motion, split windows, landscape and full visual parity remain unverified.
