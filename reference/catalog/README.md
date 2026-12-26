# SwiftUI catalog on iPhone and iPad

Use Xcode with an iOS 27.1 or later 27.x simulator runtime, XcodeGen and Python
with Pillow. The catalog uses the SDK's `ArrangementView`. The XCTest queries
expect English system labels. Run the commands from the repository root.

```sh
./scripts/compare-catalog --check
./scripts/compare-catalog iPhone
./scripts/compare-catalog iPad
./scripts/compare-catalog iPhone --interactions --screenshots
./scripts/compare-catalog iPad --interactions --screenshots
```

`--check` compares the page assignments with [the inventory](../../docs/swiftui-components.json)
and the interaction plan with the XCTest methods. It runs offline. Each live
invocation creates its own simulator, runs in light and dark appearances, then
removes that simulator. Keep the printed `target/catalog-*` directory with its
original sources and results.

**Page captures** record a foreground SwiftUI window and check its appearance,
dimensions and nonblank content. Review both contact sheets and inspect the
full-size PNGs before judging visibility. Adaptive layouts can collapse columns,
hide items or move actions into menus. In `results.json`, a `page` entry identifies
the containing scene, `configured` marks functionality present but inactive, and
`excluded` gives the platform or scene limitation. Read these alongside the
individual captures and failures. To retry one page, append `--page documents`,
for example. The [document browser](https://developer.apple.com/documentation/swiftui/documentlaunchview)
declares plain-text support. The title can fade in before the browser. The runner
checks that both regions have content and retains early frames in separate PNGs.
The test never opens or creates a document.

## Inspect native interactions

The [XCTest cases](CatalogTests.swift) use simulated touch and typing. Dedicated
[interaction scenes](GesturePage.swift) expose binding changes alongside native
controls. Separate [response scenes](ResponsePage.swift) let the tests change
available space, data, fills and animation state. The page captures keep their
original layouts. Repeat `--test` for a focused run in both appearances.

```sh
./scripts/compare-catalog iPad --interactions --test testJoinedGlass --test testPanels
```

Read each `interactions.json` alongside the corresponding test log and
`.xcresult` bundle. The plan names the launch page, SwiftUI APIs and gestures
for each case. Each appearance records the actual XCTest results and fresh
window conditions keyed by case. The runner checks the OS, device family,
appearance and page. A passing case requires all its assertions to hold.
Several API names can share a single gesture. For a passive component, the
test changes its inputs through a control and checks the resulting frame,
accessibility value, state or pixels.

Add `--screenshots` to export the named PNGs from passing cases. To export
from an existing run without starting a simulator, point `$run` at the directory
containing `interactions.json`, `light.xcresult` and `dark.xcresult`.

```sh
./scripts/compare-catalog --extract-screenshots "$run"
```

The exporter preserves the Xcode bundles and writes files such as
`light/testJoinedGlass Joined glass.png`. Each export rebuilds
`screenshots.json` from fresh Xcode attachment lists. The viewer ignores files
outside that index. Open either bundle in Xcode to inspect other attachments
and diagnose failures.

### Measure the linear indicators

Run `testIndicatorUpdates` or the full interaction suite with `--screenshots`.
Set `$phoneTests` and `$tabletTests` to the directories containing each
`screenshots.json`. For a second background, include the page capture
directories `$phone` and `$tablet`. The measurement command runs offline.

```sh
./scripts/compare-catalog --measure-indicators "$phoneTests" "$tabletTests" "$phone" "$tablet"
```

The JSON reports sizes in points and sRGB colors for the default blue
`ProgressView` and the `.accessoryLinearCapacity` gauge. The command locates
long blue runs at two thresholds and checks that both locate the same edges.
It follows the unfilled track to the background, then checks the fill width
within one display pixel for the 25% and 75% readings. The writing page's
65% progress target falls between whole points and allows half a point of
rounding. Its gauge is circular and falls outside this check. Color samples
use channel medians from 6 × 2 pt patches to limit the effect of dithering.

## Read the 27.3 results

The [iPhone 17](../../evidence/interaction/apple-27/catalog/iPhone.json) and
[iPad A16](../../evidence/interaction/apple-27/catalog/iPad.json) receipts
record iOS and iPadOS 27.3 (24C64) on Xcode 27.3 (27C47). Both simulators ran
in portrait with standard motion, transparency and contrast. All 34 cases passed
on both devices in both appearances, for 136 executions. Each device and
appearance produced 45 named screenshots from 29 cases, for 180 screenshots.
The receipts describe the inputs and responses checked in each case.

The 99 named SwiftUI targets include 43 of 45 Must have, 36 of 53 Good to
have and 20 of 36 Post-1.0 entries. The separate [touch tests](../../scripts/compare-touch)
exercise the Slider. The Settings scene is unavailable on these simulators.
The counts describe native reference coverage. Glassloom platform checks
remain separate.

| Area | What the tests check |
| --- | --- |
| Glass and actions | Hold, release outside, tap again, double tap and tap a disabled button. Separate and rejoin two interactive glass buttons and check both spacing and midpoint color. |
| Toolbars and menus | Cancel a bottom toolbar action by dragging away. Check individual dispatch, title and overflow menus, toolbar search, context-menu dismissal and a disabled menu entry. |
| Selection and editing | Tap the actual switch track, verify the bound state, change a segment, hold the Stepper in both directions and tap each limit. Select and remove dates, pick a color and check text lengths. |
| Search and navigation | Type a query, accept a suggestion and change scope. Open a link, navigate back, expand a sidebar group, switch tabs and check the accessory's destination. |
| Collections | Expand and collapse rows, select nested and top-level rows, invoke a swipe action, scroll to both ends and pull to refresh. |
| Presentations | Cancel and confirm alerts, check popovers, inspector and full-screen cover, pull a sheet and expand it to the large detent. Verify the file picker's cancellation callback. |
| Layout | Change the proposed width from 320 to 160 pt and back. Check the selected title, wrapping, separator width and the gap between labels. Insert a wider grid row and check both adaptive grid directions. |
| Identity and visibility | Reverse rows and check that each place keeps its visit count. Remove all rows, check disabled actions and use the empty view to recreate a place. Jump between the ends of both lazy stacks. |
| Drawing | Reverse white and black fills and sample inside and outside shape boundaries. Check layer order and contrast reversal in four gradients. Measure symbol size and the accessible name of a title hidden beside an icon. |
| Time and state | Check progress and capacity at 25% and 75%, pause a timeline and trigger a phase sequence and keyframes. Press Home in the simulator and return to the same window with its selection intact. |

### Settled glass

The joined-glass test samples a 2 pt square between equal circles on a fixed
gradient. The center is at x = 201 pt on iPhone and x = 410 pt on iPad. The
accessibility frames follow two different symbol widths, which put the first
probe about 6 pt too far right. These runs use the center of the rendered pair.

The table gives mean sRGB channel values on a 0–255 scale. The settled glass
brightened the gap in light appearance and darkened it in dark appearance.
The samples describe settled states only. Shape changes during the transition
remain unmeasured here.

| Simulator | Appearance | Joined | Separated | Rejoined |
| --- | --- | ---: | ---: | ---: |
| iPhone | Light | 199.3 | 150.0 | 199.3 |
| iPhone | Dark | 156.0 | 165.0 | 156.0 |
| iPad | Light | 199.3 | 150.0 | 199.3 |
| iPad | Dark | 156.0 | 165.0 | 156.0 |

### Backdrop contrast

The backdrop fixture places 12 pt black and white stripes behind each surface.
Two 2 pt samples, 6 pt to either side of center, differ by 255 code values when
exposed. Each cell below shows the absolute difference after covering the
stripes. The test also checks that glass leaves a corner exposed. This single
stripe width cannot establish blur radius, vibrancy or equivalence across
materials.

| Simulator | Appearance | Ultra thin | Thin | Regular | Thick | Ultra thick | Default glass |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| iPhone | Light | 0.0 | 0.0 | 0.0 | 1.0 | 1.0 | 31.0 |
| iPhone | Dark | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 47.0 |
| iPad | Light | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 32.0 |
| iPad | Dark | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 49.0 |

### Linear progress and capacity

The [20 indicator measurements](../../evidence/interaction/apple-27/catalog/indicators-all.json)
show 4 pt high fills on both simulators. Inside the group box, progress and
capacity each occupied 72 of 288 pt at 25% and 216 of 288 pt at 75%. On the
plain writing page, the 65% progress fill occupied 240 of 370 pt on iPhone
and 512 of 788 pt on iPad.

The table gives the measured sRGB colors. The same fill appeared over both
backgrounds. The visible track color depended on its background. These
composited samples alone cannot identify SwiftUI's underlying color or opacity.

| Surface | Appearance | Fill | Track | Background |
| --- | --- | --- | --- | --- |
| Group box | Light | `#0087FC` | `#DADADF` | `#F2F2F7` |
| Group box | Dark | `#0090FC` | `#3D3D41` | `#1C1C1E` |
| Plain | Light | `#0087FC` | `#E4E4E5` | `#FFFFFF` |
| Plain | Dark | `#0090FC` | `#2B2B2E` | `#000000` |

### Limits of these observations

The timeline check sees a changed tick and 450 ms of stability after pausing.
The phase test records arrival at the final phase. The keyframe test checks that
the input to the moving view crosses 0.5 and returns below 0.1. Their frame
cadence, interruption behavior and displayed trajectories remain open.
The scene test checks that the same window retains its selection after
returning from Home. A cold start and restoration into a second window
remain open.

During calibration a 290 pt pull refreshed the phone and left the tablet
idle. Pulling through 55% of the scroll view height triggered both. On the
catalog's Stepper with a range of 0 to 5, holding increment for 2.2 s from zero
reached four on both devices. The limit tests use 3.2 s holds. These observations
leave the minimum refresh distance and the Stepper repeat interval open.

The phone exposes the Saved tab directly. The tablet selects it through the
Library section. The color picker closes through a button on the phone and an
outside tap on the tablet. The link test handles the URL inside the app. The
file test cancels without selecting a file. Editing checks character counts
and never reads the clipboard.

## Review pages alongside results

Set `$phone` and `$tablet` to the printed **page capture** directories with
their original PNGs. For the local screenshots, set `$phoneTests` and
`$tabletTests` to the two **interaction run** directories. Each
`--interactions` argument lets the viewer discover `screenshots.json` beside
its receipt. Choose an attachment title to compare the same case side by side
on both devices in both appearances. Several controls can share a case.

```sh
python3 scripts/review-catalog.py --catalog "$phone" --catalog "$tablet" \
  --interactions "$phoneTests/interactions.json" --interactions "$tabletTests/interactions.json"
open target/catalog-review.html
records=evidence/interaction/apple-27/catalog
python3 scripts/audit_interactions.py \
  --interactions "$records/iPhone.json" --interactions "$records/iPad.json"
```

For a results-only review, pass the two saved JSON receipts used in the audit
to the viewer. The repository stores those receipts separately from local
screenshots and result bundles.

The index searches SwiftUI and Rust names and lists open checks. The audit
groups controls by behavior and locates shared glass, contact and spring code.
Pass `--run "$recording"` once per 27.x `compare-touch` folder to inspect contact
phases and binding changes. Use `--json` to keep the readings.

These native checks leave Glassloom comparisons, physical display timing,
pressing again before the spring settles, pointer and keyboard traversal,
accessibility settings and assistive technology open. Use [the touch studies](../../scripts/compare-touch)
for recorded trajectories and [the spring checks](../../scripts/check-springs)
for sampled position and velocity.
