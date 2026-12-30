# SwiftUI catalog on iPhone and iPad

Historical runs are available [on demand](../../docs/integration.md#recheck-the-archived-comparisons). Restore the listed inputs before running examples that read from `evidence/`.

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
invocation creates disposable simulators and removes them on exit. The
default run checks both light and dark appearances. Keep the printed `target/catalog-*` directory with its
original sources and results.

The catalog reads the foreground scene's key window one second after the
page appears. If the simulator is still activating it, the catalog checks
every 250 ms for up to ten more seconds. The `windowSample` field counts
these checks starting at one. A missing record still fails validation.
This wait runs independently of the gestures and keyboard events.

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
The page test never opens or creates a document.

## Recheck a single appearance

To investigate a failure, rerun the named test on a new simulator with
the same appearance. For example, to isolate document creation from a
preceding light run, use the following command.

```sh
./scripts/compare-catalog iPhone --interactions --screenshots --appearance dark --test testDocumentScene
```

Keep the first run and the isolated result separately. A successful
retry shows that the action can work in isolation. It cannot clear an
order-dependent failure in the full suite. Without `--appearance`, the
runner still requires both appearances.

To compare keyboard interruptions, repeat the same test selection with
`--us-english`. This option sets the language and region only on a newly
created simulator, restarts it and checks the settings before launch.
Omit it to use the host defaults. Keep the resulting `en_US` receipts
separate. For example, on an iPad run both commands.

```sh
./scripts/compare-catalog iPad --interactions --screenshots \
  --test testCommandPanels --test testEditingCommands --test testTextCommands
./scripts/compare-catalog iPad --interactions --screenshots --us-english \
  --test testCommandPanels --test testEditingCommands --test testTextCommands
```

The optional `automationWarnings` recorded for each appearance identify
XCTest animation timeouts and keyboard setup prompts by test. Check these
even when all assertions passed. A timeout while waiting for system
animations cannot measure a control’s frame latency.

## Inspect native interactions

The [XCTest cases](CatalogTests.swift) use simulated touch and typing. Dedicated
[interaction scenes](GesturePage.swift) expose binding changes alongside native
controls. Separate [response scenes](ResponsePage.swift) let the tests change
available space, data, fills and animation state. The [adaptive scenes](AdaptivePage.swift)
exercise size classes, scroll edges and system sheets. The page captures keep
their original layouts. Repeat `--test` for a focused run in both appearances.

```sh
./scripts/compare-catalog iPad --interactions --test testJoinedGlass --test testPanels
```

To repeat the added adaptive, keyboard and presentation cases, run the same
selection on each family. The tests send simulated shortcuts to the catalog
app using XCTest.

```sh
for family in iPhone iPad
do
  ./scripts/compare-catalog "$family" --interactions --screenshots \
    --test testArrangement --test testColumns --test testBadges \
    --test testLocalImage --test testInputBorder --test testToolbarSpacing \
    --test testEdgeStyles --test testSharePreview --test testFileTransfers \
    --test testDocumentPreparation --test testShortcuts --test testBoundedSlider
done
```

Run the document scene independently to create and edit a new local file.
The test uses the document browser on a fresh simulator for each family.

```sh
./scripts/compare-catalog iPhone --interactions --screenshots --test testDocumentScene
./scripts/compare-catalog iPad --interactions --screenshots --test testDocumentScene
```

The [command scenes](CommandPage.swift) use the standard commands on the
catalog's `WindowGroup`. Run these four cases together to check focus,
selection, panel visibility and toolbar customization without changing the
clipboard. After a panel run the runner reinstalls the catalog for dark
mode to clear the inspector layout. If the suite includes the document scene,
it starts a new disposable simulator for dark mode. An app reinstall alone
can leave the previous document in the system browser.

```sh
for family in iPhone iPad
do
  ./scripts/compare-catalog "$family" --interactions --screenshots \
    --test testCommandPanels --test testEditingCommands --test testTextCommands \
    --test testToolbarCommands
done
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

To compare the first attempt with a later run, set `phone` and `tablet`
to the page folders. Use `phoneTests` and `tabletTests` for the original
XCTest folders and `phoneRetry` and `tabletRetry` for the repeats.

```sh
python3 scripts/review-catalog.py --catalog "$phone" --catalog "$tablet" \
  --interactions "$phoneTests/interactions.json" --interactions "$tabletTests/interactions.json" \
  --recheck "$phoneRetry/interactions.json" "$tabletRetry/interactions.json" \
  --output target/catalog-review.html
```

Open the HTML file locally. Select **Incomplete or failed XCTest** to
find gaps in the first run. **Cases run again** shows entries with a
repeat. The state picker labels the later images separately. Add another
`--recheck` for each subsequent group of receipts. The viewer links to
the original PNGs, so keep the folders beside the report.

### Check repeated interaction captures

A document browser can announce its title before it draws the window.
The document tests now wait for two consecutive nonblank frames to
settle before saving each still. They compare grayscale previews of the
middle 80% of the screen, sampled at 128 × 160. Each preview needs a
brightness range of at least 20/255. Every sample must change by at most
6/255. A five-second timeout fails the test. Only untimed document stills
use this wait.

Compare state images from the same simulator model, locale and system
settings. Supply the first XCTest folder followed by one or more reruns
with `--screenshots` exports.

```sh
python3 scripts/catalog_states.py iPhone "$phoneTests" "$phoneRetry"
python3 scripts/catalog_states.py iPad "$tabletTests" "$tabletRetry"
```

The tool checks the matching case, launch receipt, appearance, screen
size and PNG for each named state on iOS or iPadOS 27.3. Each row lists
mean absolute channel error, changed pixel count, count with a channel
difference of at least eight, peak difference and the enclosing bounds
in points at that threshold. It excludes the same status and bottom strips
as the page comparison. States missing from the first run are listed
separately. The tool flags a body spanning fewer than 20 levels in every
channel for inspection and leaves that pair unscored. The viewer keeps
the original image available with a warning.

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

The [0.3 rerun](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/0.3/README.md)
includes first-attempt failures and the focused reruns that followed.
The counts below refer to the earlier combined baseline.

The [iPhone 17](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/iPhone.json) and
[iPad A16](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/iPad.json) receipts
record iOS and iPadOS 27.3 (24C64) on Xcode 27.3 (27C47). Both simulators ran
in portrait with standard motion, transparency and contrast. Each of the 51
cases passed on both devices in both appearances, for 204 executions. Each device
and appearance produced 79 reviewed screenshots from 46 cases, for 316 screenshots.

Each receipt combines five independent successful sessions. The `sessions`
field lists the source revision, cases and exit status for each. The first
34 cases retain their original results from `78a89804`. The next 12 cases
ran together on a fresh pair of simulators with sources from `90f4e5f7`.
Three command cases used `b62094cc`. The toolbar comparison used `f80c40fc`.
The document scene used `314e6d57`. The original case plans, launch conditions
and attachments remain unchanged.

The baseline's 122 named targets include 44 of 45 Must have, 48 of 53 Good
to have and 30 of 36 Post-1.0 entries. The [separate PasteButton
test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/0.3/paste/README.md)
brings the current plan to 52 cases and 123 targets, including 31 Post-1.0
entries. The other eleven APIs are unavailable on these devices.
The test taps and holds with a fresh unsupported content type, checks for
zero deliveries and uses an adjacent action. It never seeds a pasteboard
or loads a provider.

For [supported text](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/0.3/paste/accepted/README.md)
run `./scripts/compare-catalog iPhone --accepted-paste --screenshots` and
repeat with `iPad`. The extra case uses `simctl pbcopy` on the disposable
simulator. It checks delivery, cancellation and a subsequent tap. The
standard run skips it. Grade the supported and unsupported receipts
separately so one cannot fill a missing appearance for the other.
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
| Adaptive layouts | Change the local horizontal size class from compact to regular and back. Check both panels of a split arrangement. Swap table columns with each simulator's native size class. |
| Values and inputs | Change a text badge and hide a numeric badge by returning it to zero. Compare two input outline shapes and type in the field. Hold the stepped slider and drag past both ends. |
| Local images | Pass invalid image data, verify the failure phase, then load an in-memory PNG and check its black and white halves. |
| Command routing | Send Shift-Command-J and Shift-Command-K. Check separate callbacks for the group after New Item and the Places menu. |
| Toolbar commands | Compare the system menu with and without `ToolbarCommands`. Open customization on iPad, then verify the secondary action on both devices. |
| Editor commands | Undo and redo a field edit, release focus and read back the value. Select all in an attributed editor, apply and remove underline, then replace the selection. |
| Navigation commands | Check the sidebar shortcut on both size classes. Open and close the inspector with the keyboard, cancel a toolbar drag and confirm that the next tap works. |
| Document scenes | Start in the native document browser, create a plain-text route and change the new document through its binding. |
| System actions | Read the share preview title and dismiss outside. Cancel two file destination pickers. Cancel document preparation before the browser can open a new file. |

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

### Toolbar spacing and scroll edges

The spacing test taps each action and measures the center-to-center distance
when a bottom toolbar switches from a fixed to a flexible spacer. The scroll
test swipes vertical stripes under a navigation bar, then changes its top
edge from soft to hard at the same scroll offset.

The last two columns show mean absolute changes in sRGB channel values
on a 0–255 scale. The test samples 2 pt squares from x = 40 to 120 pt at
2 pt intervals. The near row lies 2 pt below the navigation bar to avoid
the separator. The control row lies 64 pt below the bar. This comparison
isolates the settled edge effect. Its response during a swipe remains open.

| Simulator | Appearance | Fixed (pt) | Flexible (pt) | Near edge | Control row |
| --- | --- | ---: | ---: | ---: | ---: |
| iPhone | Light | 60 | 298 | 56.3 | 0.0 |
| iPhone | Dark | 60 | 298 | 52.2 | 0.0 |
| iPad | Light | 56 | 756 | 44.6 | 0.0 |
| iPad | Dark | 56 | 756 | 43.2 | 0.0 |

### Linear progress and capacity

The [20 indicator measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/indicators-all.json)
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
import test cancels without selecting a file. Editing checks character counts
and leaves the clipboard alone.

The share fixture previews “Blue inlet” for the payload “Lagoon” and taps the
outside dismissal region without choosing a destination. The export fixture
only opens the destination picker. The move fixture writes a marker in the
disposable app's temporary directory, cancels the move, verifies the original
bytes and removes the marker. The document browser exposes two controls
named “New trip”. The test waits for the browser title and taps the wide
action. Its preparation callback counts the attempt and throws
`CancellationError`.

The [document scene](Catalog.swift) launches a separate SwiftUI app with
`DocumentGroupLaunchScene` and `DocumentGroup` in place of the usual
`WindowGroup`. The test taps the wide “Create route” action, checks for
“Route Lagoon”, changes the file binding and verifies that “Route Pine”
replaces the initial text. The viewer opens the XCTest images directly
because the still catalog has no page for either scene. The light iPhone
browser attachment caught an empty transition frame. The combined viewer
uses the final edited document for all four runs and keeps the earlier
attachments in the source bundles. This checks creation
and in-memory editing on disposable devices. Reopening, saving, recovery,
conflicts and sharing remain unverified.

The split arrangement uses a local size-class override, keeping the device
in portrait. The table uses the actual device size class. The input test
compares pixels from the same `TextInputBorderShape` drawn separately at
240 × 100 pt and checks typing in the real field. The large shapes changed at
the sampled corner. The unfocused `.roundedBorder` field
rendered identically under both shape settings on each device in both
appearances. The offline RGB comparison covered a 310 × 115 pt region
centered horizontally and starting 165 pt above the screen midpoint.
Focus animations and other field styles remain open.

### Keyboard and window behavior

XCTest sends keys to the active simulator app. The simulator sometimes
ignored the first shortcut during calibration. The current panel test waits
for the detail pane, sends an unmodified right arrow, resets the layout
and pins a stop before the shortcut. The editor tests send the same arrow
after the opening tap on iPhone. On iPad they attach the keyboard before
focusing. If the English (United States) Keyboard Detected prompt
appears, the test chooses Not Now. A separate multilingual introduction
can still delay XCTest while the editor is focused.
The tests check each shortcut on its first attempt after that setup.

Command-Z and Shift-Command-Z changed the field binding in both
directions. Command-A selected all five
characters of “Shore”. Command-U toggled underline across that selection
without changing the characters. Typing “Hill” then replaced the selection.
The editor tests establish the responses with the command groups installed.
The editor's own handling of those shortcuts may also contribute.

Control-Command-S hid and restored the iPad sidebar. The compact phone
remained on the detail page. Control-Command-I opened and closed the
inspector on both devices. A downward drag from the iPad's top toolbar
during calibration moved the app into a floating window. A later launch
reported 702 × 1013.5 pt in place of 820 × 1180 pt. The recorded tests use
the bottom toolbar for cancellation and check that the window frame stays
fixed. Floating windows and external displays remain open.

### Vertical scrolling and control tracking

Run this supplemental case separately from the main catalog cases. It uses a
single [scroll view](GesturePage.swift) and keeps the original coverage count.

```sh
./scripts/compare-catalog iPhone --scroll-tracking --screenshots
./scripts/compare-catalog iPad --scroll-tracking --screenshots
```

Use the two printed run directories to build an offline comparison. The
viewer checks both appearances and embeds all 40 original screenshots.

```sh
python3 scripts/review-scroll-tracking.py "$iphone_run" "$ipad_run" --output target/scroll.html
```

Switch between **At rest** and **After lift** to see how the page moved
under the contact. The dots and arrows show the requested start and end
positions. The resting view uses the final reset screenshot. Select a crop
to inspect the entire frame without the overlay.

The [test](CatalogTests.swift) starts on the off switch thumb, the selected
middle segment or the thumb of a slider at 50%. XCTest requests an 80 or
720 ms hold, a 148 pt upward drag at 300 pt/s and a 550 ms pause before lift.
The displacement is the change in the heading's vertical position after
release. A downward drag in the margin restores the scroll position. A tap
restores a switch that changed. The next two drags start with 450 ms holds,
move right and then back left in separate contacts and check both outcomes.

Each `interactions.json` records 12 rows per appearance under
`modes.light.tracking` and `modes.dark.tracking`. The runner compares the
initial control frames and requested drag endpoints across appearances.
`Changes` counts SwiftUI `onChange` notifications across the three bindings.
`edits` counts start and end callbacks from the slider. These counters are
cumulative and include the switch reset. The attachments show the states
after lift, before any reset.

The [iPhone 17](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-tracking/iPhone.json)
and [iPad A16](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-tracking/iPad.json)
receipts use iOS and iPadOS 27.3 (24C64) in portrait. The same control can
give different results depending on the delay before moving.

| Starting point | Up after 80 ms | Up after 720 ms | Next right and left drags |
| --- | --- | --- | --- |
| Off switch thumb | Page scrolled, switch stayed off | Page stayed still, switch turned on | After a reset tap, on then off |
| Selected middle segment | Page scrolled, selection stayed put | Page and selection stayed put | Far, then Mid |
| Slider thumb at 50% | Page and value stayed put | Page and value stayed put | 100%, then 50% |

The short switch and picker drags moved the heading 138 pt on iPhone and
131 pt on iPad in both appearances. The other vertical drags moved it 0 pt.
The slider reported no editing callbacks during either vertical drag. The
two horizontal drags each produced a start and an end. These are observations
at specific positions and requested delays. The receipts cannot identify a
gesture recognizer's cancellation phase, the precise handoff threshold or
the behavior of an unselected segment or bare slider track.

#### How long before the page stops scrolling?

Two independent experiments use the same three controls. The first varies
the delay before moving. The second adds two delays on the bare slider
track and changes the drag speed. Both run on disposable simulators.

```sh
for family in iPhone iPad
do
  ./scripts/compare-catalog "$family" --scroll-timing --screenshots
  ./scripts/compare-catalog "$family" --scroll-speed --screenshots
done
```

To inspect each contact, give the viewer the `interactions.json` files
from the four timing and speed directories above. Use the original two
scroll-tracking directories for the positional arguments.

```sh
python3 scripts/review-scroll-tracking.py "$iphone_run" "$ipad_run" \
  --timing "$phone_timing/interactions.json" "$tablet_timing/interactions.json" \
  --speed "$phone_speed/interactions.json" "$tablet_speed/interactions.json" \
  --timing-images --web evidence/web/scroll-tracking/chromium.json \
  --previous evidence/web/scroll-tracking/before.json --output target/scroll.html
```

Expand **Native timing** and select the start of a drag to inspect its
full screenshot. The viewer embeds 216 frames. With only the [archived
reports](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/scroll-tracking/README.md#replay), omit
`--timing-images` to keep the timing tables alongside the original 40 frames.

The [iPhone](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-timing/iPhone.json)
and [iPad](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-timing/iPad.json)
timing runs each record 36 drags per appearance. At 300 pt/s, the switch
and the selected segment use 12 requested delays from 80 to 720 ms. The
slider starts at 50%. Six delays start on the thumb, six on the bare track
72 pt to its right. Each contact moves 148 pt up and pauses for 550 ms
before lift. All tests use simulated touch in portrait on 27.3 (24C64).

Each row pairs XCTest's requested `holdMs` with observed `UITouch` timestamps.
This timing fixture and the starting-point comparisons below use a window
observer. It cannot win recognition, block another recognizer or delay
touch delivery. It records the initial point, travel and timestamps
without writing a control value.
`contact.at1Ms`, `at10Ms` and `at17Ms` give elapsed time to the first delivered
move reaching each distance. A single event can cross several distances.
`contact.origin` is in seconds on the device's uptime clock.

For the [iPhone](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-timing/iPhone-speed.json)
and [iPad](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-timing/iPad-speed.json)
speed runs, the script applies the
[XCTest variant](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-timing/speed.patch)
to the temporary project copy. It checks the bare track at 100 and 120 ms
at 300 pt/s in dark and light, then repeats the switch, selected segment
and bare track at 80 and 100 ms with 150 and 600 pt/s in light alone.
These recordings remain separate from the earlier 48 drags.

The [first speed calibration](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-timing/speed-calibration.json)
failed when a fast swipe moved the heading 388 pt despite exactly 148 pt
of touch travel. The replay still checks finger travel within 1 pt. At
600 pt/s it records page displacement independently, then checks the return
to the original position and bindings before the next contact.

At 300 pt/s the switch, selected segment and bare track shared a boundary on
both devices and appearances. The page scrolled at 80 ms and stayed still
at every longer tested delay, starting at 100 ms. With 80 ms requested,
the first delivered move reaching 10 pt arrived around 133 ms after touch
down. With 100 ms requested, it arrived around 166 ms. The switch turned
on only for the contacts that kept the page still. The selected segment
never changed. Contacts starting on the slider thumb kept the page still
even at 80 ms. All slider values remained at 50%.

The light speed checks help explain why the requested hold alone is
insufficient. At 80 ms, slowing the drag to 150 pt/s let the page stay
still at all three starting points. Increasing it to 600 pt/s moved the
heading 385–388 pt on iPhone and 368–369 pt on iPad. Both speeds kept
the page still at 100 ms. At 600 pt/s the six scrolling contacts reached
10 pt in 117–133 ms. The other six reached 10 pt at 150 ms.
This is consistent with competition between elapsed time and distance
traveled. It does not establish a precise timer or a fixed minimum distance.

#### Where does the contact start?

These two supplemental cases use the same three controls and scroll view.
Each case records 16 contacts per device and appearance, with a screenshot
after each release. The standard catalog still counts each control once.

```sh
for family in iPhone iPad; do
  ./scripts/compare-catalog "$family" --scroll-origins --screenshots
  ./scripts/compare-catalog "$family" --scroll-distance --screenshots
done
```

The switch starts off for a contact on its exposed right side at 75% of
the width. XCTest taps it on before a contact on the exposed left at 25%.
The picker starts on Mid, with Near and Far centered at 1/6 and 5/6 of
the width. Drags travel at a requested 300 pt/s and pause for 550 ms at
the endpoint. A tap uses the XCTest tap gesture. Its `holdMs` of zero
means no requested pause. Read the delivered duration in `contact.endMs`.

The `events` array lists SwiftUI changes observed during the measured
contact through the settled readback. `setup` and `resetEvents` list
changes from separate taps. The tests check that the switch is off, the
picker is on Mid, the slider is at 50% and the page is back at the top
before the next trial. Changes in the visible counters include all three
groups. A release frame cannot establish when the glass began moving.

The [iPhone](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-origins/iPhone.json)
and [iPad](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-origins/iPad.json)
recordings use simulated portrait touch on 27.3 (24C64). Both appearances
gave the following results in the first 16 contacts.

| Start and motion | Switch | Segmented picker |
| --- | --- | --- |
| Exposed side or unselected segment, 80 ms then 148 pt up | Page moved, value stayed put | Page moved, Mid stayed selected |
| Same start, 720 ms then 148 pt up | Page held, value flipped | Page held, Mid stayed selected |
| Same start, 450 ms then across | Flipped even when released over the original thumb | Selected the opposite outer segment |
| Thumb or Mid, 450 ms then 96 pt sideways and 148 pt up | Flipped toward the other side | Selected Near to the left and Far to the right |

Across the four runs, 40 of 64 contacts changed a binding once. The 16
early vertical drags moved the page 138 pt on iPhone and 131–135.5 pt
on iPad. Each reached 10 pt of travel about 133 ms after touch down.
The eight held vertical drags over an unselected segment left both the
page and the selection unchanged.

The second 16 contacts on [iPhone](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-origins/iPhone-distance.json)
and [iPad](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-origins/iPad-distance.json)
compare shorter holds, travel and taps. The switch flipped once in each
direction for an 80 ms crossing and a tap. After 450 ms it also flipped
when released 5% inside the opposite edge or after traveling 96 pt,
roughly 50 pt beyond that edge. Crossing between the two outer segments
at 80 ms selected the opposite segment. A tap or a 20 pt slide toward
Mid at either 80 or 450 ms selected the segment where contact began.
All 64 of these contacts changed a binding once and left the page still.
The 16 taps lasted about 66–67 ms. Across both cases, XCTest used
32 setup taps and 96 recovery gestures outside the 128 measured contacts.

With `--screenshots`, both cases write `selection.json`. Each entry in the
[release samples](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-origins/selection)
lists median RGB values from 2 pt squares, left to right. The script adjusts
the sample height by measured scroll and checks the switch at 25% and 75%
of its width. It samples each segment at 72% of its own width to avoid
the text. The brightest sample must match the binding. The test only
checks selection position on this fixture. Repeat the check with
`./scripts/compare-catalog --extract-screenshots "$run"` using a retained
Xcode result directory.

The [iPhone calibration](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/scroll-origins/calibration.json)
failed in light and dark when a tap on Near left Mid selected. Publishing
the touch timestamp on the enclosing view at lift interfered with picker
selection. A first-contact tap also failed after an extra 650 ms of
settling. Delaying publication restored the tap. The final fixture stores
timestamps in an independent child view so it can report them immediately.
Both cases were rerun with that change. Use the calibration only to diagnose
the observer.

### First shortcut on a fresh launch

Run `./scripts/compare-catalog iPad --first-shortcut` or substitute `iPhone`.
This diagnostic runs the panel case alone and checks the XCTest log for
Control-Command-S as the first key event. Its four runs are separate from the
204 baseline executions. A failed assertion returns a nonzero exit status.
Open the result bundle to see the first screenshot even on a failed run.

The [iPad report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad.json)
records two failures. In [light](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-light.png)
and [dark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-dark.png),
the sidebar stayed open and the Show Sidebar button never appeared during
the six-second check. An earlier light calibration did hide the sidebar on
the first shortcut, so the failure can vary between launches.
The [iPhone](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPhone.json)
stayed on compact detail in both appearances. Its subsequent inspector
shortcut worked. Unchanged detail alone cannot prove delivery of the first key.

#### First key after a pause

In a [separate iPad run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-idle.json)
on iPadOS 27.3 (24C64), XCTest waited three seconds after the pin count
changed and checked that Routes was still hittable before sending any key.
The [first light frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-idle-light-first.png)
shows the system keyboard detection prompt over a collapsed sidebar.
The [next frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-idle-light-settled.png)
shows detail alone. In dark mode the sidebar remained visible
[immediately](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-idle-dark-first.png)
and [after six seconds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-idle-dark-settled.png).
The [second shortcut](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/iPad-idle-dark-second.png)
hid it. This still counts as a first-key failure. The pause did not reliably
prevent it. Test order, keyboard attachment and appearance are confounded.

To repeat, apply [the diagnostic patch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/first-shortcut/idle.patch)
to a clean checkout of `d2ab8325` and run `./scripts/compare-catalog iPad --first-shortcut`.
Only the test changes. Both observations stay outside the baseline.

### Toolbar commands

Apple [describes toolbar customization](https://developer.apple.com/documentation/swiftui/view/toolbar%28id%3Acontent%3A%29)
with an identified toolbar. The test launches the same editor twice,
first omitting `ToolbarCommands` and then including it. Option-Command-T
and Control-Command-T leave the primary action present. The fixture reads
the public `UIMenuBuilder` toolbar group after keyboard input. Without the
group the inspection returns no items. Adding it registers the system
Customize Toolbar command on both devices.

A fixture button presents the original system menu elements alongside a
dismissal action. On iPad the command opens the native Customize panel.
The test checks the removal instructions and closes the panel with Done.
On iPhone the menu omits the command, and the secondary actions appear
under More. Find stop increments the search count once on each device
in both configurations. These results cover the app-provided menu surface.
Hardware keyboard menu visibility, reordering and persistence remain open.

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
