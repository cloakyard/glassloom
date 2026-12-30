# Inspect a running Web app from a coding agent

Historical runs are available [on demand](integration.md#recheck-the-archived-comparisons). Restore the listed inputs before running examples that read from `evidence/`.

In a Glassloom 0.3 development checkout, Codex, Claude Code or any shell client can inspect a local UI, send input and verify a change in one Chromium process. The [CLI](../site/scripts/inspect.mjs) uses standard input and output. It opens no server and needs no MCP configuration. Start with [installation](agent-inspection.md#first-replay). Include `examples/inspect` in sparse checkouts.

For a glass surface you can drag, use the built-in scene `app/aperture`. Its [sample replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/README.md#web-and-mobile) checks pickup, reversal, release, a shape change and the settings panel at phone width. Run from a full checkout or include `site/src/aperture`, `crates/glassloom/examples/aperture`, `crates/glassloom/examples/fieldwork` and `evidence/interaction/aperture` alongside the usual inspection files.

## Verify a real control

The [Dispatch example](../examples/inspect/dispatch/index.html) mounts a live Glassloom surface. Two buttons control a route card and an invisible overlay. Run these commands at the repository root.

```sh
mkdir -p target/inspect
node site/scripts/inspect.mjs verify app/dispatch --renderer webgl \
  --target route.save --target map.block > target/inspect/route.json
node site/scripts/view-inspection.mjs target/inspect/route.json target/inspect/route.html
```

Open `target/inspect/route.html` locally. Select any row to see its bounds on the captured frame. Switch between checked targets to follow the browser's hit stack from front to back. The viewer verifies each PNG's hash and size and requires a fresh HTML path under `target/inspect`. Use `tree` instead of `verify` for a hierarchy without hit tests.

To reproduce a failure, keep one session open and send the following requests. The first verification should fail. The second should pass, and the tap should change `route.save.pressed` to `true` in its tree node.

```sh
node site/scripts/inspect.mjs drive app/dispatch --renderer webgl > target/inspect/route.jsonl <<'JSON'
{"id":1,"op":"tap","target":"map.block"}
{"id":2,"op":"wait","ms":550}
{"id":3,"op":"verify","target":"route.save"}
{"id":4,"op":"tap","target":"map.block"}
{"id":5,"op":"wait","ms":550}
{"id":6,"op":"verify","target":"route.save"}
{"id":7,"op":"tap","target":"route.save"}
{"id":8,"op":"quit"}
JSON
```

This demonstration exits 1 because a required check failed. Keep the failed receipt. The frontmost element is `route.overlay`, with opacity 0, z-index 40 and pointer events enabled. A good fix removes the overlay when inactive or intentionally makes a decorative layer ignore pointer events. For an actual edit, send `reload` and repeat the failing check in the new generation.

```sh
sed -n '4p' target/inspect/route.jsonl > target/inspect/blocked.json
sed -n '7p' target/inspect/route.jsonl > target/inspect/clear.json
node site/scripts/view-inspection.mjs target/inspect/blocked.json target/inspect/blocked.html
node site/scripts/view-inspection.mjs target/inspect/clear.json target/inspect/clear.html
```

An agent can follow this instruction directly.

> Inspect the fixture with the Glassloom CLI. Before changing code, verify the named control and identify the topmost interceptor from the hit stack. Fix the owning component. Reload, repeat the same check and prove the action changed the intended state. Include both receipts and any remaining device checks.

## Check the result of an action

A reachable point can still leave a control unchanged. In a `drive` session, look for `check` in `ready.ops`. Use `check` to confirm the starting state, then add `expect` to the action. The following example checks the save button’s size and verifies that tapping it changes its state while leaving the blocker off.

```sh
node site/scripts/inspect.mjs drive app/dispatch --renderer webgl --capture never <<'JSON'
{"id":1,"op":"check","expect":{"route.save":{"pressed":false,"visible":true,"minHeight":44}}}
{"id":2,"op":"tap","target":"route.save","expect":{"route.save":{"pressed":true},"map.block":{"pressed":false}}}
{"id":3,"op":"quit"}
JSON
```

Change the tap target to `route` to try a failure. Tapping the card succeeds geometrically, but `route.save` stays unpressed. The reply has `status:"failed"` and a `failures` entry with the target, field, expected and actual values. You can still send another action in the same session. The session exits 1 after a failed check.

- Give `expect` one to sixteen named targets. Each name must resolve uniquely. Anonymous `n123` positions can change during an action and are rejected. Use `{}` to inspect a target by presence alone, or `{"present":false}` to require its absence. Duplicate names fail either check.
- Check boolean `visible`, `hidden`, `clipped`, `disabled`, `inert`, `ariaHidden`, `readOnly` and `focused`. For `pressed`, `checked`, `selected` and `expanded`, you can also request `"mixed"` or `null` for an unset state. A missing target fails even when the requested value is false or null.
- Check the full bounding rectangle with inclusive `minWidth`, `minHeight`, `maxWidth` and `maxHeight` in CSS pixels. Add `clipped:false` to check the inspector’s rectangular clip estimate. Use [edge checks](#check-the-edges-of-a-control) separately for pointer reachability.

Use `expect` on mouse, touch, keyboard, focus, fill, background and wait actions. Malformed expectations fail before input. After input, the inspector checks once, after the requested trace interval if present. It resolves the current controls even if a render replaced the originals. The trace itself follows the original elements. Check the initial state separately to distinguish an actual change from an already satisfied condition.

Read `observed.nodes` for the requested controls and their ancestors in body order. These [smaller replies](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/inspection-state/README.md) retain full node bounds and states. Use `tree` for unrelated siblings and glass composition. Blocked input keeps the original hit diagnostic and full tree. From Playwright, call `await checkState(page, expect)` from [tree.mjs](../site/scripts/inspect/tree.mjs) and assert `passed` on the result.

## Inspect swipe actions in Inbox

The [Inbox fixture](../examples/inspect/inbox/app.mjs) uses three real `mountSwipeActions` rows. A tap on a message toggles its read state. Swipe left or focus a row and press ArrowRight to reveal its trailing controls. The tray ID stays stable while its buttons are remounted.

| Row | Tray | Open width in CSS px | Action IDs |
| --- | --- | ---: | --- |
| `maya` | `maya.tray` | 75.5 | `maya.later` |
| `nico` | `nico.tray` | 111.75 | `nico.remind` |
| `iris` | `iris.tray` | 140.75 | `iris.later` and `iris.flag`, each 70.375 px |

From the repository root, capture the initial tree, drag the third message, trace its release and tap Flag.

```sh
mkdir -p target/inspect
node site/scripts/inspect.mjs drive app/inbox --renderer webgl --viewport 390x520 --appearance dark --capture never > target/inspect/inbox.jsonl <<'JSON'
{"id":1,"op":"tree"}
{"id":2,"op":"down","target":"iris"}
{"id":3,"op":"move","x":95,"y":354}
{"id":4,"op":"up","trace":{"targets":["iris","iris.tray"],"ms":750}}
{"id":5,"op":"verify","targets":["iris.later","iris.flag"]}
{"id":6,"op":"tap","target":"iris.flag"}
{"id":7,"op":"snapshot"}
{"id":8,"op":"quit"}
JSON
```

On macOS 27.3.1 with headless Chromium, the mouse drag exposed 100 px at step 3 and settled at 140.75 px. The emulated tap made `iris.flag-set` visible, closed the tray and returned focus to `iris`. Run `node site/scripts/test-inspect-inbox.mjs` to derive the drag from the live row bounds, check the exposed edge through release and exercise all four actions and Reset. This runs in WebGL and in the solid fallback with reduced motion. For simulator touch comparisons see the [SwiftUI swipe study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/speed/carry/README.md).

## Drive a touch gesture

Check that the initial `ready.ops` includes `touchStart`. Run this example to hold a row, drag it 100 CSS px, cancel the drag and retry with a timed swipe. Use the coordinates below at 390 × 520. For other viewports, calculate the starting center and move points from the current `iris.rect`.

```sh
mkdir -p target/inspect
node site/scripts/inspect.mjs drive app/inbox --renderer webgl --viewport 390x520 --capture never > target/inspect/touch.jsonl <<'JSON'
{"id":1,"op":"touchStart","target":"iris","x":195,"y":354}
{"id":2,"op":"wait","ms":120}
{"id":3,"op":"touchMove","x":95,"y":354}
{"id":4,"op":"touchCancel","trace":{"targets":["iris","iris.tray"],"ms":140}}
{"id":5,"op":"touchStroke","target":"iris","x":195,"y":354,"path":[{"ms":30,"x":183,"y":354},{"ms":60,"x":135,"y":354},{"ms":90,"x":95,"y":354}],"endMs":110,"trace":{"targets":["iris","iris.tray"],"ms":750}}
{"id":6,"op":"verify","targets":["iris.later","iris.flag"]}
{"id":7,"op":"tap","target":"iris.flag"}
{"id":8,"op":"quit"}
JSON
```

On macOS 27.3.1, Chromium's emulated touch exposed 75 CSS px at step 3. The first 25 px went to touch pickup. The tray stayed inert. Cancellation restored the original row at step 4 without marking it read. The second swipe opened the tray. Check `iris.flag-set.visible` and `iris.focused` after step 7.

Each successful touch command reports the browser's trusted events in `touch`. A matching press means the intended element was on the actual pointer-down path. `start` gives the initial coordinates. `moves` contains up to the first 60 delivered `[ms,x,y]` pointer samples, with times relative to pointer down. `pointerMoves` counts all delivered pointer moves. One finger can produce two distinct endings.

- On a normal release, `pointerEnd` is `pointerup` and `touchEnd` is `touchend`.
- After a scroll takes over, `pointerEnd` can be `pointercancel` while `touchEnd` is still null. Finish the finger with `touchEnd` or `touchCancel` before starting another gesture.

Use `touchStroke` for short strokes. It skips per-move tree reads and frame waits. Compare requested offsets against `touch.moves` and `touch.lastEventMs` before grading speed. A cold browser can delay a stroke and Chromium may combine move events. With [a trace](#measure-a-gesture), add `trace.touchStartMs` to each event time to align it with `trace.rows[].ms`. For a completed stroke, the last event marks the end of contact. A negative start means the finger was already down when sampling began. This measures browser input and layout. Physical touch, frame presentation and mobile Safari timing require separate validation.

### Interrupt a swipe with a second finger

Check `ready.ops` for `touchAdd` before testing simultaneous contacts. Run this sequence at 390 × 520 to drag Iris's message, touch Maya's message and lift the original finger first. Continue moving the second finger to check whether it can reopen either tray.

```sh
mkdir -p target/inspect
node site/scripts/inspect.mjs drive app/inbox --renderer webgl --viewport 390x520 --capture never > target/inspect/fingers.jsonl <<'JSON'
{"id":1,"op":"touchStart","target":"iris","x":195,"y":354}
{"id":2,"op":"touchMove","x":95,"y":354}
{"id":3,"op":"touchAdd","finger":2,"target":"maya","trace":{"targets":["iris","iris.tray","maya"],"ms":120}}
{"id":4,"op":"touchEnd","finger":1}
{"id":5,"op":"touchMove","finger":2,"x":50,"y":190}
{"id":6,"op":"touchEnd","finger":2}
{"id":7,"op":"quit"}
JSON
```

At step 3 both fingers are down. The original row should return to rest and both trays should be hidden. At step 4, `touch.active` should contain only 2. Check that neither message became read or revealed actions by step 6. The [Inbox test](../site/scripts/test-inspect-inbox.mjs) also reverses the lift order, presses the same row twice and retries with a fresh swipe. Both orders passed on macOS 27.3.1 in Chromium with WebGL at 390 × 520 and the solid fallback with reduced motion at 820 × 1180.

`touch.active` lists the finger numbers still down according to the browser. Once another finger joins, `touch.contacts` contains each contact in start order, including completed ones. Look up each by `finger`. The outer `touch` fields keep describing finger 1 even after it lifts. Check `primary` to see which pointer Chromium designated primary. With a finger down, `tree` and `snapshot` include the contact state.

All contact times use the first pointer down as zero. Add `trace.touchStartMs` to a contact's `startMs`, `pointerEndMs` or `lastEventMs` to find that event on the frame timeline. Only use `pointerEndMs` after the pointer stream ends. `latestTouch` gives the last observed touch as `[ms,x,y]`, even if the browser already cancelled that finger's pointer for scrolling.

## Read the hierarchy and hit result

`tree.nodes` contains the body and every descendant element in light DOM order, including hidden elements. Follow `parent` IDs to rebuild the tree. Unique `data-gl-inspect` names are durable. Anonymous `n12`-style IDs only identify positions in the current snapshot. Re-read the tree after edits, navigation or reordering. Duplicate aliases fall back to anonymous IDs.

Each record includes tag, inferred role, full `rect`, estimated `clipRect`, opacity, visibility, pointer events, stacking index and control states such as focus, selection, checked, pressed, expanded, disabled and read-only. Bounds and input coordinates use viewport CSS pixels. For a PNG multiply coordinates by the capture scale. The clipping estimate handles rectangular overflow. The real point test uses `document.elementsFromPoint`, so rounded corners, overlaps and transforms can affect the result. A descendant can receive the hit on behalf of a button. Native inputs with opacity zero can legitimately own the touch.

A `display: contents` wrapper stays in the tree for DOM ownership. It has no box of its own, so its children keep the surrounding clip, opacity and glass group. Check the child control's `visible` state when deciding where to tap.

### Inspect a popover

After opening a menu, check the item with `verify --edges`. In browsers supporting `:popover-open`, the open popover starts a fresh viewport clip, opacity calculation and glass group. Its own overflow can still clip a menu item. The page stays interactive and an explicit `inert` wrapper still blocks the menu.

### Inspect a native modal

With `dialog:modal` support, opening a dialog with `showModal()` marks background nodes `inert`, clears their suggested actions and returns `reason: "inert"` for visible blocked targets. Inspect again after closing to see which controls can receive input. A dialog opened with `show()` or the `open` attribute keeps its ordinary layout and does not block the page. Setting `aria-modal` alone does not promote a control.

Follow `parent` for DOM ownership. Each promoted dialog starts a new viewport clip, opacity calculation and glass group. It escapes an inert wrapper. Explicit `inert` on the dialog or descendants still blocks those controls.

Several dialogs can match `:modal` simultaneously. The inspector checks the browser hit at the viewport center, including a dialog's backdrop, then checks focus if needed. If neither identifies a dialog, it conservatively treats all targets as inert until a fresh observation can identify the active layer. Browsers without selector support retain ordinary DOM estimates and point tests.

### Inspect how glass is grouped

Run `node site/scripts/inspect.mjs tree app/aperture --renderer webgl --viewport 390x844` and inspect `tree.composition`. The field appears when at least one visible element owns a live Glassloom surface (`data-gl-live`) or declares a custom surface (`data-gl-inspect-surface`). An opaque fallback can have no live surfaces.

* `surfaces` lists owner IDs. Use the tree to check whether controls that move together share a background. Place related text, numbers and images on a common plane.
* `nested` identifies overlapping ancestor and child owners. Review the pair at rest and during input. A moving selection or thumb can legitimately sit above its track. Known Glassloom selections and thumbs are listed separately in `feedback`.
* `corners` reports measured and expected radii when two neighboring insets agree within 0.5 CSS px and the radii differ from the concentric fit by over 1 px. For a flat inset button add `data-gl-inspect-inset` to its element. A 28 px outer corner with an 8 px inset normally calls for a 20 px inner radius, capped by half the child size.

On macOS 27.3.1, the headless Aperture comparison used WebGL 2 and WebGPU in both appearances at 2×. Run the same query with `--viewport 390x844`, `820x1180` or `1280x800`, `--appearance light` or `dark`, and `--scale 2`. The 12 initial layouts each reported three feedback pairs and no other nested owners. Scene, material and shape selectors used matching outer and inner heights within each viewport. The phone reported 62 and 54 CSS px. Tablet and desktop both reported 44 and 44. These are DOM bounds, including the marker box.

These are layout hints. They cannot see unrelated siblings drawn into one canvas, unstated shader bounds or the optical silhouette. Use untransformed, axis-aligned boxes with circular CSS pixel radii. Compare the frame before changing a surface. No labels, style strings or attribute values are added to the report.

Use repeated `--target` options to query several centers in one browser task or a single target with `--at 90,120`. Check `hits[].actual`, `stack`, `interceptedBy` and `reason`. A successful check proves geometric reachability at that point. Assert the resulting state or callback after input to verify behavior. Roles and suggested actions are inferred from the DOM. Framework component names, canvas internals, closed shadow roots and the platform accessibility tree require separate instrumentation.

### Check the edges of a control

A transparent layer can block just the end of a tab. Add `--edges` to check the center and four edge midpoints of each target in the same layout.

```sh
node site/scripts/inspect.mjs verify app/aperture --renderer webgl --viewport 390x844 \
  --edges --target aperture.scene-1 --target aperture.scene-3 --target aperture.sample
```

Each hit includes its `target`, `sample` (`center`, `top`, `right`, `bottom`, `left`), point and browser stack. Filter for `reachable === false` to find a failing edge. The offline viewer opens the first failure. Hidden or missing controls return one failure without a sample. Any failure makes the command exit 1. Omit `--edges` to check a specific point with `--at`.

The four side points sit 2 CSS px inside the full bounding box, capped at a quarter of its width or height. Using the full box exposes clipped controls. Midpoints avoid the corners of a capsule. An irregular or rotated face may deliberately exclude a point. Inspect the frame before changing the control. Five points can miss a narrow obstruction between samples.

In a live session send `{"id":1,"op":"verify","targets":["aperture.scene-1","aperture.scene-3"],"edges":true}`. In Playwright call `verifyTargets(page, targets, undefined, {edges:true})`. The [Aperture comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/target-lookup/README.md#checking-control-edges) covers 14 controls across three viewport sizes.

## Keep the app warm

For rapid corrections, capture the full tree once and use `probe` on a unique `data-gl-inspect` target between edits. The [lookup benchmark](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/target-lookup/README.md) measures handle and hit checks on a 4,004-node document. Each call resolves the current element and checks the live page. Request a new tree after an edit before reusing anonymous positions.

Run `node site/scripts/inspect.mjs drive SCENE` and keep stdin open. Read the initial `ready` reply with ID 0 before sending commands. Use one JSON object per line up to 4096 characters, a nonnegative integer `id` and `op`. Include the current `generation` on commands tied to previous geometry. The inspector processes lines in order. Each response includes `schema`, `status`, `session`, `generation`, source fingerprint `input`, build fingerprint `build` and `elapsedMs` for that request. Invalid input is sanitized. Sessions with a failed command exit 1 even if a later command passes. Invalid CLI usage exits 2.

Successful `ready`, `reset` and `reload` replies include `startup`. Its `method` is `queue` for WebGPU, `fence` for WebGL 2 and `none` for Solid. The measured `waitMs` is already included in `elapsedMs`. The inspector waits once for submitted work on the active glass canvas. A stalled load uses the command deadline. No wait is added between gesture samples.

In interactive software sessions Chromium uses CPU rasterization for the page and 2D canvases. The requested glass renderer remains active. Keep the renderer, adapter and inspection mode fixed when comparing pixels. The [first-swipe measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/inspection-motion/startup/README.md) show how to separate startup time, input delivery and frame callbacks. Screen presentation and physical touch need separate measurements.

| Operation | Request fields and behavior |
| --- | --- |
| `tree`, `snapshot` | Return the current full hierarchy. Snapshot also saves a PNG. |
| `check` | Read [named controls and their ancestors](#check-the-result-of-an-action) without sending input. Requires `expect`. |
| `probe`, `verify` | Supply `target` and optional `x`, `y`. Probe observes the point even when blocked. Verify fails an unreachable point and also accepts `targets` for several controls. Without coordinates, verify accepts `edges:true` to check five points per control. Neither sends input. |
| `click`, `tap`, `down` | Supply `target` and optional `x`, `y`. The inspector checks the point before sending browser mouse or touch input. A blocked target fails the request. |
| `move`, `up` | Continue a mouse press with `x` and `y`. Omit coordinates on release to use the last position. Use `wait` with `ms` from 0 to 5000 to hold. |
| `touchStart`, `touchAdd` | Start finger 1 at a verified `target` with optional `x` and `y`. To add another, send `touchAdd` with a verified target and an unused `finger` number from 2 to 5. Numbers become available again when the whole gesture ends. Mouse presses and a second `touchStart` are rejected while a finger is down. |
| `touchMove` | Supply viewport `x` and `y`. Include `finger` when more than one contact is down. Use `wait` to hold. |
| `touchEnd`, `touchCancel` | Use `touchEnd` with `finger` to lift just that finger or omit it to lift all. `touchCancel` interrupts every remaining finger together. Omit coordinates and target. Reset and reload discard active input. |
| `touchStroke` | Supply the same starting fields as `touchStart` and a `path` of 1–60 viewport points with `x`, `y` and strictly increasing integer `ms` offsets from 1 to 5000. Release follows the last move unless `endMs` schedules a hold through a later offset up to 5000. |
| `focus`, `fill`, `key` | Focus a target, fill an editable plain text or search field using synthetic `text` up to 256 characters, or send `key`. Supported keys include Tab, Shift+Tab, arrows, Space, Enter, Escape, Home, End, PageUp, PageDown, Delete and Backspace. |
| `background` | On the player, choose `name` of `light`, `dark` or `detail`. Use a live renderer so a repaint can be confirmed. |
| `reset`, `reload` | Start a clean context and advance the generation. Reset reuses the built bytes. Reload rebuilds from current source. A source change invalidates the old session until reload. |
| `quit` | Close the session. End of input also closes it. |

Use `--capture never` for fast checks and `snapshot` when a picture is useful. Default verification includes a PNG. The live session retains its last eight captures. A changed document, protected field, renderer mismatch, stale layout during capture or expired 20-second command deadline invalidates the observation. Inspect `status` and `reason` and reload as appropriate. Keep fixtures synthetic. Screenshots include visible page content even though tree JSON omits labels and text values.

## Measure a gesture

Attach `trace` to a live action to sample one to sixteen named elements on browser animation frames, starting before dispatch. Choose an extra observation interval of 1–5000 ms after the action. The default is 500 ms. For example, use these lines with `drive player/position --renderer webgl` at the default 390 × 520 viewport.

```jsonl
{"id":1,"op":"background","name":"detail"}
{"id":2,"op":"down","target":"position","trace":{"targets":["position","play"],"ms":200}}
{"id":3,"op":"move","x":310,"y":246}
{"id":4,"op":"up","trace":{"targets":["position","play"],"ms":700}}
{"id":5,"op":"snapshot"}
```

`trace.rows` starts and ends with explicit measurements. In between it records the same elements' `[x,y,width,height]` on each callback, with `null` after removal. The summary reports width stretch, compression and center travel from the initial rectangle. Choose the moving face to measure deformation. An input's hit area can stay fixed throughout a spring. The measured p50 and p95 intervals exclude the two explicit samples. These are callback times. Captures and measurement work can perturb timing.

### Find jumps and delayed callbacks

Add `motion` to a trace to locate large steps and long gaps. This example tracks a message relative to its row during a touch swipe. It asks for a warning above 16 CSS px per sample at an expected 60 callbacks per second. These are review thresholds. They do not change the browser refresh rate or cause a failed command.

```sh
mkdir -p target/inspect
node site/scripts/inspect.mjs drive app/inbox --renderer webgl --viewport 390x520 --capture never > target/inspect/swipe.jsonl <<'JSON'
{"id":1,"op":"touchStroke","target":"iris","x":195,"y":354,"path":[{"ms":30,"x":183,"y":354},{"ms":60,"x":135,"y":354},{"ms":90,"x":95,"y":354}],"endMs":110,"trace":{"targets":["iris","iris.row"],"ms":600,"motion":{"hz":60,"stepPx":16,"relativeTo":"iris.row","direction":"left","reversePx":0.5}}}
{"id":2,"op":"quit"}
JSON
```

1. Read `trace.motion.targets[0].first` for the first step above the limit, or `max` for the largest. Compare `trace.rows[row-1]` with `trace.rows[row]`. The signed `delta` is the change in x, y, width and height. The largest corner displacement determines `stepPx`, so even a centered expansion counts. Check `steps` before interpreting zero `overLimit`. Detached or empty boxes and an unrecorded tail cannot establish continuity.
2. Check `delayed` on that step and `trace.motion.gaps` for the first and longest callback gaps. A gap above 1.5 expected intervals counts as delayed. Explicit endpoints have `delayed:null`. A large step across a long gap has no intermediate evidence. Repeat in a warm session before attributing it to an animation. These measurements cannot establish dropped display frames.
3. Look in `trace.motion.events` for trusted pointer presses, moves while pressed, releases and cancellations. Compare the event timestamp `ms` with `observedMs` at the capture listener. A release and re-grip with the same `nextRow` had no sample between them. The browser's `pointerId` is independent of the inspector's finger number. Check `eventsTruncated` before drawing conclusions from a missing input. At most 256 events are retained.

Use an integer `hz` from 30 to 240 and a nonnegative `stepPx`. Omit `relativeTo` for viewport motion. Otherwise include the reference in `targets` and use a stable container. Its initial size sets the scale for the other boxes. This removes shared translation and positive axis-aligned scaling. Layout resizing, rotation and perspective need separate checks. The original viewport bounds stay in `trace.rows`. In Playwright, pass the same motion options as the fifth argument to `traceBounds`.

The inspector calculates motion on the host after recording. [Time to analyze the samples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/inspection-motion/scan/README.md) is separate from the callback gaps measured during the gesture.

The [Inbox replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/inspection-motion/README.md) shows why it helps to record the first swipe separately. The same motion could cross a long callback gap on first use and stay below the step limit on both retries.

### Check for backward travel

When a face should move in one direction, set `direction` to `left`, `right`, `up` or `down` in `trace.motion`. These are physical directions in the viewport or the chosen reference box. The inspector measures each target's center along that axis, so a centered stretch alone produces no reversal. The optional nonnegative `reversePx` tolerance defaults to 0.5 CSS px and requires a direction.

In the example above, read `trace.motion.targets[0].reverse` for the message face.

- `count` and `totalPx` cover backward steps strictly larger than the tolerance. `first` and `max` identify the first and largest such steps, or return `null`. Use the step's `row` and `delayed` alongside the trusted input events.
- `excursion` reports the largest retreat above tolerance from an earlier peak, with `fromRow`, `row` and `reversePx`. It can reveal slow drift even when every individual step stays below tolerance. It is `null` when no qualifying retreat was observed. Missing geometry breaks the comparison.

An intentional return after cancellation or a spring settling after overshoot can also move backward. Check the requested gesture and the final value before treating a reversal as a defect. In the [startup comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/inspection-motion/startup/README.md), the two WebGL reversals measured 8.395 and 8.883 CSS px. Both were smaller than the 16 px step threshold.

### Compare motion across backgrounds

For repeatable slider, switch and button tests use a motion matrix. The player advances input, control springs and their surface together on each virtual tick. It records both the visible face and the geometry requested by the glass layer. A slow browser paint can delay a screenshot without advancing the gesture.

```sh
node site/scripts/inspect.mjs matrix player/position --scenario stretch-return \
  --hz 120 --renderer webgl --capture frames > target/inspect/slider.json
node site/scripts/view-motion.mjs target/inspect/slider.json target/inspect/slider.html
```

Also try `player/position` with `regrip`, `player/repeat` with `drag-on` or `drag-cancel` and `player/play` with `press-exit` or `triple-tap`. Use both `--hz 60` and `--hz 120`. Add `--reduced-motion` to test accessibility behavior. For an actual WebGPU adapter use `--renderer webgpu --adapter hardware`.

To find dropped presses, run the following replay. It uses [iPhone contact times](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/matrix/README.md#three-rapid-taps) with two gaps shorter than a frame. In the offline viewer, step through the three taps and check that the button grows on the third tap and compresses during recoil. With reduced motion, check the tint instead. Synthetic pointer events test feedback. They do not generate browser clicks.

```sh
node site/scripts/inspect.mjs matrix player/play --scenario triple-tap \
  --hz 120 --capture frames > target/inspect/taps.json
node site/scripts/view-motion.mjs target/inspect/taps.json target/inspect/taps.html
```

To compare the two virtual rates, run the same command with `--hz 60` into `target/inspect/slider-60.json`. Run `node site/scripts/compare-motion.mjs target/inspect/slider-60.json target/inspect/slider.json`. This checks every common timestamp, rejects mismatched build or gesture settings and locates the first disagreement. [Recheck the archived Apple GPU runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/matrix/README.md) without a browser.

The matrix changes the artwork under the same controls while holding appearance constant. It compares state, event counts, target bounds, grip, lift and trajectory on light, dark and detailed backgrounds. The light trajectory is stored once with named columns. Failures identify the first divergent tick. Step through the trajectory and inspect real checkpoint PNGs separately. The virtual rate is the simulation rate. Callback intervals exclude screenshot pauses. Physical frame presentation, optical agreement with iOS and GPU time require separate measurements.

If a slider or switch flashes while the outline looks stable, check `failures` for `opacity` or `magnification` on each background. The matrix checks both requests on every active thumb frame against the player's default touch response, with a tolerance of 0.001. Read `actual.firstMs` for the first affected tick, `actual.count` for the number of affected ticks and `actual.observed` alongside `actual.expected` for the first mismatch. These are requested lens settings. Confirm visible changes separately in rendered frames.

The [matrix test](../site/scripts/test-inspect-matrix.mjs) injects a single switch frame with missing opacity on the detailed background and excess zoom on the dark background. With synthetic touch at 60 Hz in headless Chromium 161 on macOS 27.3.1, both errors appeared at 33.333 ms, between the initial and pickup screenshots. The bounds and lift still matched. For geometry changes, `centerSpeed` and `widthSpeed` use the same delivered boxes as `center` and `width` before rounding. A layout change during a paint request now appears in the speed at that tick.

In a paired Chromium 161 run, the inspector reused measured boxes across bounds, motion and trace output. The WebGL 2 software replay used 8,849 calls to `getBoundingClientRect()` across 1,575 simulated ticks, down from 10,748. The runs captured a slider stretch and three taps at 120 Hz and a switch drag at 60 Hz, each on three backgrounds. States and event counts matched. Of 66 screenshot pairs, 65 matched byte for byte on the first run. The light slider’s final frame differed once and matched on repeat. These counts measure layout queries, not frame rate.

## Register your own app

1. Copy [Dispatch](../examples/inspect/dispatch/app.mjs) to `examples/inspect/my-app` in a trusted workspace. The CLI reads only regular `index.html` and `app.mjs` files there. Choose a lowercase name starting with a letter and up to 48 letters, digits or hyphens. Use `app/my-app` as the scene.
2. Keep `<meta charset="utf-8">` in the document and load `<script type="module" src="./inspect.mjs"></script>`. Import the local package from `./glassloom/index.mjs`. The inspector substitutes the exact versioned package path. Embed synthetic styles and artwork locally.
3. Keep the live glass canvas at `#lens` and hide it on the solid path. Set `document.body.dataset.glInspectReady` from the real surface state to `WebGPU`, `WebGL 2` or `Solid`. Identify controls with unique `data-gl-inspect` names such as `route.save`. Names start with a letter and accept letters, digits, underscores, dots and hyphens up to 64 characters. Reserve `n` plus digits for the inspector.
4. Use `tree` to discover controls and `verify` to confirm points. Run a clean test after the warm session. The registration stays outside the distributed Web ZIP. The CLI rejects arbitrary page URLs, evaluation commands and unregistered network requests. Only run trusted fixture code.

Already using Playwright in a separate synthetic application? Import the [browser helpers](../site/scripts/inspect/tree.mjs) directly in your test. Pass your existing Page. This route uses your test's own page, permissions and data policy.

```js
import assert from "node:assert/strict";
import {verifyTargets, traceBounds} from "./site/scripts/inspect/tree.mjs";

const before = await verifyTargets(page, ["route.save", "map.block"]);
assert.ok(before.passed, JSON.stringify(before.hits));
const {trace} = await traceBounds(page, ["route.save"], () =>
  page.locator('[data-gl-inspect="route.save"]').click(), 600);
const after = await verifyTargets(page, ["route.save"]);
assert.equal(after.tree.nodes.find(n => n.id === "route.save").pressed, true);
assert.equal(trace.summary[0].detachedAtMs, null);
```

On macOS use [native replay and point queries](agent-inspection.md#query-a-saved-native-frame) to inspect saved glass rectangles, probes and actual input samples. A native component hierarchy and authoritative native hit stack remain open work.
