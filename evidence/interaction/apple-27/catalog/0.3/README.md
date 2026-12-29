# Native catalog audit for Glassloom 0.3

On December 27, 2026, Xcode 27.3 (27C47) ran the SwiftUI catalog on
an iPhone 17 simulator and an iPad A16 simulator with iOS and iPadOS 27.3
(24C64). Both devices used portrait orientation, light and dark appearance,
and XCTest simulated touch and typing. Every result below concerns the
native reference. Glassloom desktop and browser behavior need their own
comparisons.

## First pass

| Device | Light | Dark | Unsuccessful cases |
| --- | ---: | ---: | --- |
| [iPhone 17](iPhone.json) | 49/51 | 50/51 | Panel shortcuts and editor focus in light, document creation in dark |
| [iPad A16](iPad.json) | 51/51 | 50/51 | Document creation in dark |

**200 of 204 executions passed.** A single case can cover multiple entries.
117 of 122 directed targets passed with matching conditions in all four
combinations. The remaining five were DocumentGroup, DocumentGroupLaunchScene,
SidebarCommands, InspectorCommands and TextEditingCommands. The first
pass omitted 12 entries. [Eleven](../desktop.md) are unavailable on iOS.
A [separate PasteButton test](paste/README.md) now covers unsupported
content. The [supported paste study](paste/accepted/README.md) checks
exact text delivery, drag cancellation and a second tap separately.

The runner recorded cases individually, including missing launch conditions
when the system document browser failed to open the new document. Keep this
pass separate from the [previous baseline](../../../../../reference/catalog/README.md#read-the-273-results).

## Investigating failures

| Attempt | Results | Observation |
| --- | ---: | --- |
| 1 · [Phone light](iPhone-light-recheck.json), [phone dark](iPhone-dark-recheck.json), [tablet dark](iPad-dark-recheck.json) | 2/4 | The phone failures repeated in light. Document creation passed on a fresh device in each dark run. |
| 2 · [Phone](iPhone-scene.json) and [tablet](iPad-scene.json) | 17/20 | Both document cases passed in both appearances on each device. The tablet missed a panel shortcut in each appearance. The dark editor test stalled at a keyboard introduction and the test app was stopped. |
| 3 · [Phone panels](iPhone-panels.json), [tablet panels](iPad-panels.json), [phone text](iPhone-text.json), [tablet text](iPad-text.json), [tablet fields and indicators](iPad-fields.json) | 9/12 | All four panel runs passed when attaching the keyboard after the detail appeared and before layout reset. Both phone text runs passed. The tablet missed editor focus three times. Its light text recording shows the system keyboard setup prompt covering the editor. |
| 4 · [Tablet keyboard sequence](iPad-keyboard.json) | 6/6 | Panel shortcuts, editing and formatting passed in both appearances. The light text case logged eight animation timeouts. |
| 5 · [Tablet light](iPad-isolated.json) and [tablet dark](iPad-isolated-dark.json) | 2/2 | Formatting passed on a separate new simulator for each appearance. |
| 6 · [US English tablet](iPad-us.json) | 6/6 | The same three cases passed with US English. The dark text case still logged eight animation timeouts. |
| 7 · [Phone documents](iPhone-painted.json) and [tablet documents](iPad-painted.json) | 8/8 | Both tests passed in both appearances. All 20 document screenshots show content. |

The focused attempts recorded 50 passes in 58 executions. Some cases
repeat the same gesture with different setup. The later successes do
not replace the four failures from the first pass. On the tablet,
both grouped formatting sequences logged eight XCTest animation timeouts
in one appearance, light with the default locale and dark with US English.
The keyboard introduction alone cannot account for the waits. Neither run
exercised the new dismissal of the specific keyboard detection prompt.

The first dark launches reported a DocumentManager error after an app
reinstall. Recents still contained the earlier file. The runner now creates
a fresh disposable simulator between appearances when testing document
creation. It leaves existing personal simulators alone. A new complete
suite is needed to test ordering effects after these changes.

## Appearance and indicator measurements

All 100 page captures were nonblank. In the [repeat comparison](../repeatability.json),
78 of 96 primary pairs matched at every unmasked pixel. Six more differed by at
most two levels per channel. Check dates, animation phase and presentation
state before treating a difference as a regression. The four additional
Files comparisons matched. The status area, bottom inset and a live clock
on the artwork page were excluded as recorded in the comparison.

[All 20 indicator measurements](../indicators-all.json) reproduced the
earlier readings, including fill bounds and colors for ProgressView and
Gauge. Still images do not establish motion, touch latency or accessibility.

## Repeating a captured state

[Phone states](iPhone-states.json) and [tablet states](iPad-states.json)
use the same XCTest case, named attachment, appearance and device for
each comparison. The original runs supplied 154 phone and 159 tablet images.
One of the 313 captures was blank below the system chrome, the light iPad
document browser. Both tablet browser images in attempt 2 had the same issue.
The accessibility label was visible to XCTest before the content appeared.
The new document capture waits for two nonblank, stable previews. In attempt
7, the browser skipped five phone captures per appearance and two light
and six dark tablet captures. The originals remain in the audit.

| Device | Repeated attachments | Comparable | Exact | Peak channel change of 1–7 | At least one change of 8 or more |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone | 47 | 30 | 13 | 4 | 13 |
| iPad | 59 | 48 | 29 | 0 | 19 |

Each repeat is compared with the first full suite. The 106 attachments
include 26 without an original and two pairs blocked by the blank original.
The US English override is separate. A repeated state can occur more than
once in the table. No alignment or keyboard masking is applied. The three
largest differences involve the iPad editor in dark mode. The underlined
selection appears with the accessory bar, full keyboard or keyboard
introduction. A passing binding assertion alone says little about
repeatability of the surrounding screen.

[Reproduce the comparison](../../../../../reference/catalog/README.md#check-repeated-interaction-captures)
using the local folders recorded in each report. The extra `receipt`
field links each attempt to its XCTest results here. The `difference`
columns follow the [page report](../repeatability.json). Treat XCTest
animation timeouts as a test harness diagnostic. No elapsed time in this
audit establishes end-to-end performance.

## Review the evidence

From the checkout root, run the following to check the original conditions.

```sh
d=evidence/interaction/apple-27/catalog/0.3
python3 scripts/audit_interactions.py --interactions "$d/iPhone.json" --interactions "$d/iPad.json"
```

Use the [catalog instructions](../../../../../reference/catalog/README.md)
to repeat the tests and open the local image viewer. Preserve each result
bundle and its exported images. Give each set of reruns its own
`--recheck` argument. The original failures stay visible when a later
attempt passes.

## Glass actions and tab placement

A separate run on fresh [iPhone 17](iPhone-glass-actions.json) and
[iPad A16](iPad-glass-actions.json) simulators passed 12 of 12 executions.
The button test covered a hold, release outside, another tap and disabled
input. Both interactive buttons separated and rejoined. The selected
destination appeared at the bottom on iPhone and in the top bar on iPad.
Returning to Map dispatched the second action on each device. The 16
captured frames show settled states in both appearances. Use the
[recorded reversals](../../tabs/turns/gpui/README.md) for moving lens
measurements. These repeats add no new component targets.

```sh
for device in iPhone iPad; do
  ./scripts/compare-catalog "$device" --interactions --screenshots \
    --test testTabActions --test testJoinedGlass --test testGlassButton
done
```
