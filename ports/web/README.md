# Glassloom in a browser

Historical runs are available [on demand](../../docs/integration.md#recheck-the-archived-comparisons). Restore the listed inputs before running examples that read from `evidence/`.

This experimental JavaScript port shares [glass.wgsl](../../shaders/glass.wgsl) with the desktop renderer. Try [Settings](../../site/src/pages/showcase/web.astro) at `/showcase/web/` and [Place Library](../../site/src/pages/showcase/library.astro) at `/showcase/library/`. The plain modules have no runtime package dependencies. React support is optional. Use a secure context such as HTTPS or localhost. The released GPUI crate targets desktop applications.

## Install with npm

The Web package is **`@cloakyard/glassloom`**. Until 0.3.0 is published, [test the npm archive](../../docs/integration.md#install-glassloom-web-with-npm). After publication, run this in your browser app.

```sh
npm install @cloakyard/glassloom
```

Use the [slider and glass button examples](npm.md) with a bundler such as Vite. The shader and grid engine ship with the package. [React 19](#try-the-react-editor) is optional.

## Build a standalone app

Use the [Glassloom 0.3.0 Web package or a minimal checkout](../../docs/integration.md#get-the-development-web-package) for the editors, React starter and automatic label contrast.

From the repository root, choose a new output directory. Use the latest Node.js LTS release and Python 3 (`py -3` on Windows). The [builder](build.mjs) uses Node built-ins and writes HTML, CSS, ES modules, the untouched WGSL file and the MIT license. The plain Web demo needs no npm install.

```sh
node ports/web/build.mjs ./volume-demo
python3 -m http.server 4321 --bind 127.0.0.1 --directory ./volume-demo
```

Open [Volume](http://127.0.0.1:4321/) on the same computer. Press Right to change 50% to 51%. Choose **Try the glass fader** to open [Glass strength](http://127.0.0.1:4321/?glass). Slide up to frost the panel and down to clear it. Up and Down adjust the value by one percentage point. Both controls work on the opaque fallback. The [local GPU check](http://127.0.0.1:4321/check-gpu.html) tests WebGPU and the WebGL 2 fallback.

For a standalone page served directly as ES modules, keep the generated `glassloom-<hash>` folder intact. Follow the import in the generated `app.mjs`. The [example](example/app.mjs) imports `mountSurface` and `loadShader`. The builder fills in the versioned path. Serve the directory over HTTPS or localhost with `text/css` for `.css` and a JavaScript MIME type for `.mjs`. Keep all files together. The folder name changes when a module, stylesheet or shader changes. The loader resolves the shader relative to the module and checks its full SHA-256 digest using Fetch integrity.

[The host](surface.mjs) accepts separate background and output canvases, a DOM target, a drawing function and a material function. Pass `shader: loadShader` to load the file only after acquiring a rendering context. A material supplies at least a radius in CSS pixels. Call `invalidate()` after a backdrop, position or finish change and `destroy()` when removing the view. Size and appearance changes update automatically. The host keeps the output hidden on failure. Give the foreground an opaque default fill.

## Load only the controls a page uses

In a bundled app, import the stylesheet once. Named entries share the same input and motion code as the main package.

```js
import "@cloakyard/glassloom/layout.css";
import {mountSurface, shapeLayer} from "@cloakyard/glassloom/surface";
import {loadShader} from "@cloakyard/glassloom/shader";
import {mountTouchSlider} from "@cloakyard/glassloom/slider";
import {mountGlassButton} from "@cloakyard/glassloom/button";
import {mountSwitch} from "@cloakyard/glassloom/switch";
import {mountPicker} from "@cloakyard/glassloom/picker";
```

Use `@cloakyard/glassloom` for the full public entry. The separate `/library` and `/library-settings` entries let a host choose either controller independently.

## Put a live demo in a scrolling page

Use a real link for navigation. Wrap the label and any icon in one span. The link keeps its hit area as the glass moves. Import `@cloakyard/glassloom/layout.css` and size both canvases in CSS, independently of their pixel buffers.

```html
<style>
  .demo { isolation: isolate; position: relative; display: grid; place-items: center; min-height: 240px; }
  .demo canvas { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; pointer-events: none; }
</style>
<div class="demo">
  <canvas aria-hidden="true"></canvas>
  <canvas aria-hidden="true" hidden></canvas>
  <a href="./explore.html" draggable="false"><span>Explore places</span></a>
</div>
```

Put this code in the client entry after loading `@cloakyard/glassloom/layout.css`.

```js
import {mountGlassButton} from "@cloakyard/glassloom/button";
import {mountSurface} from "@cloakyard/glassloom/surface";
import {loadShader} from "@cloakyard/glassloom/shader";

function mountDemo(host) {
  const [art, canvas] = host.querySelectorAll("canvas");
  let surface;
  const link = mountGlassButton(host.querySelector("a"), {
    invalidate: () => surface?.invalidateLayout(),
  });
  surface = mountSurface({
    art, canvas, shader: loadShader, layers: [link.layer],
    viewportMargin: 240, backdropKey: () => true,
    paintBackdrop(source) {
      const ctx = source.getContext("2d");
      const sky = ctx.createLinearGradient(0, 0, source.width, source.height);
      sky.addColorStop(0, "#176e91");
      sky.addColorStop(1, "#e4f5fa");
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, source.width, source.height);
    },
  });
  return () => { surface.destroy(); link.destroy(); };
}

const unmount = mountDemo(document.querySelector(".demo"));
```

Call `unmount()` when removing the demo. For several controls over the same artwork, share one surface and add their layers in drawing order. See [viewport scheduling](../../docs/integration.md#pause-offscreen-web-demos) for React, scrolling and changing artwork.

## Content-sized grids

For a small form with shared column widths, load `layout.css` and give the host a bounded size. Keep each row in logical reading order. If the WebAssembly file cannot load, the ordinary CSS grid remains usable.

```html
<div id="profile" class="gl-grid" style="width:100%;height:160px;--gl-columns:auto 1fr">
  <div class="gl-grid-row">
    <label for="city">City</label>
    <input id="city" value="Lisbon">
  </div>
  <div class="gl-grid-row">
    <hr data-gl-span="2" data-gl-fill="width" style="--gl-span:2">
  </div>
</div>
```

```js
import {loadIntrinsicGrid} from "@cloakyard/glassloom";

const host = document.querySelector("#profile");
const mount = await loadIntrinsicGrid().catch(() => null);
const grid = mount?.(host, {columns:2, columnGap:12, rowGap:8, trailingColumns:[1]});
```

Deploy the bundled `grid-core.wasm` asset with your app. The first call to `loadIntrinsicGrid()` fetches and compiles it. If the site's policy disallows WebAssembly, keep the CSS layout. Ordinary controls do not request this file.

The [same Rust pass as GPUI](../../docs/control-architecture.md#sharing-layout-with-web) aligns measured cells. Use `data-gl-baseline="12"` for a first baseline 12 CSS pixels from the top. Set `data-gl-fill` to `width` or `height` to fill the measured space along that axis. Vertical fill and a baseline are mutually exclusive. Column numbers start at zero. Use `bottom:true` for bottom alignment.

The adapter observes row edits, element resizing and direction attributes. Call `grid?.update()` for a synchronous layout after a batch of changes or after changing direction through CSS. Call `grid?.destroy()` on unmount. Use a lazy collection for large scrolling data sets.

## Leave room for scroll indicators

Load `layout.css` in the same document or shadow root as your controls. It sets `--gl-scroll-inset` to 14 px for a fine pointer and 8 px for a coarse pointer. These are Glassloom spacing defaults. The browser still draws native scrollbars. The virtual table supplies its own draggable indicator.

For a custom list, use `padding-inline-end: var(--gl-scroll-inset)` on the scrolling container. Use `padding-block-end` for horizontal scrolling. Keep the document direction on that container so the space follows the scrollbar. Avoid adding a second inset to a Glassloom control.

For `mountLazyCollection`, use `cellWidth: "fill"` for vertical lists, `cellHeight: "fill"` for horizontal lists or `lanes: "auto"` for grids. These adapt to the available space when the list overflows. Explicit lane counts and fixed sizes preserve the requested dimensions. Budget for the indicator when sizing those hosts. Set any override in CSS pixels before mounting.

## Disclosure and search

Pass a native button and a separate panel in the same tree to `mountDisclosure(button, panel, {expanded:false, onChange})`. The returned controller exposes `expanded`, `setExpanded(open)` and `destroy()`. A user toggle calls `onChange(open)`. Setting the state from your model does not echo the callback. The motion can reverse midflight and respects Reduce Motion. For nested navigation use `mountTree`.

Use `renderSuggestion(item, document)` on `mountSearch` to supply a fresh, noninteractive node for each option. Keep the suggestion label available to assistive technology. The search control owns focus, selection and activation. See the [search comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-comparison/README.md) and [disclosure replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/disclosure/README.md).

## Inspect the packaged controls

From a full development checkout, follow the [headless inspector setup](../../docs/agent-inspection.md#first-replay). Run `node site/scripts/inspect.mjs run material/strength --scenario drag-return --capture frames` from the repository root for the initial, held, overshoot, return and released states. For a moving glass thumb, run `node site/scripts/inspect.mjs run player/position --scenario stretch-return --hz 120 --capture frames`. The sampling rate controls the virtual gesture clock. Use `node site/scripts/inspect.mjs watch audio/volume` to replay a keyboard step on source changes. Only the fresh replay can pass. The inspector and Chromium are development tools and add no dependencies to the package.

## Support larger text

Set `lang` on the document and on any passage in another language. Include `<meta name="viewport" content="width=device-width, initial-scale=1">` and allow zoom. Keep the root at the browser default. Use flexible block sizes and let panels scroll when a narrow layout needs more lines. A fixed detent needs a scrollable content area below its grip.

Import the styles you need from the package, starting with `@cloakyard/glassloom/layout.css`. Scaling is built into these styles. Glassloom leaves the document root alone.

| Stylesheet | What scales |
| --- | --- |
| `presentation.css` | Sheet and cover content, alert titles, messages and actions. Alert actions can move onto separate rows. |
| `commands.css` and `layout.css` | Touch menu labels and shortcut hints. Long labels can wrap. Set `lang` to enable dictionary hyphenation where available. |
| `layout.css` | [Calendar](#choose-calendar-dates) headings can wrap above the arrows. [Table](#edit-a-table) rows grow together and stay on one line. |
| `documents.css` and `share.css` | File titles, body copy, editing text, share previews and actions. Keep the textarea and formatted overlay on the same font and line height. |
| `editor.css` | Search text fits the morphing field at 16–34 CSS px. Compact touch tabs stay at 11–13 px to preserve the symbol and label. Keep names short. |

iPhone and iPad WebKit use system text styles for the tested content and actions. Other browsers follow the root text size. At a 16 px root the sheet uses 17 CSS px. A 32 px root gives 34. The [measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/README.md) distinguish browser root scaling from system Dynamic Type.

For segmented pickers, use plain labels for optical magnification. Glassloom keeps multiline labels and nested markup in the DOM while the lens moves. Set `foreground: "dom"` explicitly for custom ink, icons or variable fonts. Check contrast over the lightest and darkest backdrops in both the resting and held state.

## Bring the editor controls into an app

The [Web workflow](https://github.com/cloakyard/glassloom/actions/workflows/glass-profiles.yml?branch=dev) attaches a tested `Glassloom-Web-dev-<hash>.zip` to successful pushes. Extract it and serve the `glassloom-web` folder to try the editor without building from source.

On `dev`, open [Field Notes](http://127.0.0.1:4321/editor.html) after the build above. The [markup](example/editor.html) and [module](example/editor.mjs) show how to put Liquid Glass controls above a local photo. Use Ctrl+K or ⌘K to find a section. Choose **Background** to try another photo. **Remove** restores the landscape and leaves the note intact. Import `@cloakyard/glassloom/layout.css` before `@cloakyard/glassloom/editor.css`. Set `color-scheme: light dark` for automatic appearance.

### Start with the sidebar

Mount the rail in a box with a definite height. The sidebar and inspector need only `editor.css`. Pass the editor as `container` when the app shares a window. Supply a fresh trusted SVG element for each icon, including Search and X. Search builds its rows and icons on first open and reuses them. The host chooses the active item and can decline a change while an edit is invalid.

```js
const tools = mountIconRail(slot, {
  container: editor, items, icon, selected: "crop",
  strings: {
    title: "Tools", browse: "All tools", search: "Find a tool", close: "Close",
    count: (shown, total) => shown + " of " + total + " tools",
  },
  onChoose(id) {
    if (showTool(id)) tools.update(id)
  },
})
```

Give each item a unique string `id`, a `label` and an `icon` key. Optional fields are `group`, `aliases` and `disabled`. Call `tools.setDisabled("crop", true)` to block activation in both the sidebar and open search results. Pass `false` to restore it. Disabled tools remain discoverable. Use `section: true` to mark the current section instead of a pressed tool.

Call `tools.setItems(next)` with a nonempty array of new item records to add, remove, rename or reorder tools. Keep IDs stable. The sidebar keeps surviving buttons, selection and the current search. Removing the focused tool moves focus to its former position or the last tool. Removing a focused search result returns focus to the search field. Each replacement reads availability from the new records. Call `tools.update(id)` to select a replacement if the selected ID disappears.

Arrow keys, Home and End move focus. Enter or Space chooses. Labels appear after `delay` milliseconds of hover (default 300) or immediately on keyboard focus. The search button stays outside the scrolling list and opens the full catalog. Calling `tools.update(id)` with the current tool preserves the scroll position while you browse.

Call `tools.open()` from an app shortcut. Field Notes and the React editor use Control+K or Command+K. Escape returns to the field you were editing with its selection intact. When the rail and precision field share a container, clicking or tapping search also keeps a draft like `1.` and its selection. Dismissing search adds no undo entry.

The catalog can move beside a floating keyboard or center in the zoomed viewport. It returns to the sidebar without clearing the query. A keyboard resize keeps the focused result in view. Call `tools.destroy()` before remounting.

### Try the React editor

From inside the generated Web folder or the extracted `glassloom-web` directory, use Node.js LTS and a new output directory. The generator pins the npm package. Before publication, use `node create-react.mjs ../tone-editor --standalone` in the first step for a bundled demo.

```sh
node create-react.mjs ../tone-editor
cd ../tone-editor
npm install
npm run build
npm run dev
```

Open the local URL printed by Vite. Change Exposure, press Enter and choose Undo. Narrow the window and use search to switch to Saturation. **Hide artwork** clears both canvases while the controls remain usable.

**In an existing React 19 app**, [install the package](#install-with-npm) and keep the app’s existing React and React DOM instances. Import `@cloakyard/glassloom/editor.css` for the editor.

- Start with `IconRail` from `@cloakyard/glassloom/react`. Pass immutable items, localized strings, an icon function returning SVG elements, `selected` and `onChoose`. Use `section` for document sections. Keep the icon function stable to reuse portals while typing. Pass a new array when tools change. Updating items by ID preserves an open search, including text still being composed. Changing the localized sidebar controls rebuilds the rail.
- For the inspector, call `useEditorLayout(rootRef)` and give `PrecisionField` the committed value. Apply `onPreview` temporarily. Restore the value passed to `onCancel`, which can be an earlier valid draft. Save one history entry in `onCommit`. Key the field by document and property when switching editors. The [types](react.d.mts) include refs for search and validation.
- Document and writing tools can stop here. The controls work without a canvas. For approved artwork, import [`useEditorGlass`](react-glass.d.mts) separately from `@cloakyard/glassloom/react-glass`. Pass the two canvas refs and layer refs in paint order. Keep the canvases mounted to reuse the renderer across inspector and resolution changes. Keep the source object stable, change its `backdropKey()` when pixels change and call `invalidate()`.
- Call `revoke()` **before** replacing a file or opening a protected tool. Set the backdrop to `null` and clear app-owned decoders and caches. A revoked object stays blocked for the lifetime of the hook, even across canvas replacement. Supply a fresh object for newly approved artwork. Both `opaque` and `suspended` retain permission.

### Preview the inspector and tabs

- **Layout** — `mountEditorLayout(editor, {writing: true})` arranges direct children `.gl-rail`, `.gl-destinations`, `.gl-inspector` and `.gl-stage`. Give the editor a definite size and apply safe-area padding once. Put the heading, scrolling `.gl-body` and completion actions in three consecutive children of the inspector. Leave out `writing` for tools beside a stage or in a tablet tray.
- **Keyboard** — Keep the same fields mounted during rotation. At normal zoom the editor fits the visible viewport and any reported keyboard bounds. In a short inspector, scroll the whole panel to reach the heading or Apply. Pinch zoom stays under browser control.
- **Navigation** — Pass `adaptive: {container: editor, showTogether: true, invalidate}` to `mountTabDock` for two writing panels. Both stay visible at 1000 px wide and above when taller than 560 px. Omit `showTogether` for mutually exclusive destinations. Below 700 px wide or at most 560 px tall, tabs and search move to the bottom. Keep [destinations](https://developer.apple.com/design/human-interface-guidelines/tab-bars) stable, show an empty state when content is unavailable and keep actions outside the tab list.
- **Focus** — Hiding, disabling or removing the focused tab moves focus to the selected replacement when the dock stays visible. A control outside the dock keeps focus if it already has it.
- **Selection** — Touch or press with a pen to lift the indicator. Catch it during a return spring to drag from its visible position. Once a finger starts a horizontal drag, the tint follows the tab under its horizontal position, even above or below the row. Pull past either end to preview the end tab. The current panel stays open until release. By default, lift over an available tab to open it or release outside to spring back. Press Escape to cancel. Repeating the same `dock.update({selection})` keeps the drag active. A new selection switches panels immediately and moves the indicator from its current position. Set `dir="rtl"` on the editor to mirror it. Check `--gl-editor-tint` for 4.5∶1 contrast with the indicator under either tab.
- **Outside release** — Use `mountTabDock(bar, {adaptive: {outsideRelease: "select"}})` to keep a previewed tab when a horizontal finger drag ends above, below or beyond the row. The final position must still point to the previewed column. A covered destination, a lift over another button or scrolling the dock away cancels the gesture. Omit the setting or use `"cancel"` for the default. Pens, mouse clicks and pickers still require a direct hit.
- **Glass** — Add `editorLayer(tools.rail)` and a layer for each visible group to one `mountSurface`. Use `scrollSource: editor` and invalidate the surface from the layout’s `onChange` callback. A keyboard pan can move the layers without changing the layout name. For magnified tabs, add `...tabDockLayers(dock)` once to the surface layers and pass an `invalidate` callback to the adaptive dock. This pair draws both bar and selection. Field Notes enables **Tab lens** by default.
- **Numbers** — `mountPrecisionField(slot, {label: "Exposure", unit: "EV", min: -3, max: 3, step: 0.1, value: 0, onPreview, onCommit, onCancel})` pairs a slider with a decimal draft. Up and Down step a valid number. Enter commits and Escape cancels. Set `commitOnBlur: false` to keep drafts on blur. Cancelling a drag or dragging away and back restores the original text and validation message. Both send the last valid preview to `onCancel`. Call `commit()` before Apply and stop if it returns false. Record only `onCommit` in history. Restore external state with `update(number)`.

Destroy each controller before removing its nodes. The application owns undo, file access, persistence and upgrades. Cache the entire generated module, styles and shader together. Activate updates after the host saves or discards the current draft. Field Notes saves a text file only on request. Its test worker is absent from the package.

### Expand a search tab

Open [Coastline](http://127.0.0.1:4321/explore.html) in the standalone app. Drag the lens across the tabs, tap Search, then tap the field and type **lake**. Pick the result or dismiss with Escape. On a tablet, tap the background to keep Search selected while releasing the keyboard. If the field blurs without a new focus target, the editor keeps the query and waits. Moving focus to another control outside the dock restores the tabs. Returning focus to the field continues the edit.

- Copy the [markup](example/explore.html) and follow the [mount and cleanup example](../../docs/integration.md#expand-search-from-the-tab-bar). Import `mountTabSearch` from `@cloakyard/glassloom` and load `layout.css` before `editor.css`. Only the Places menu needs `commands.css`.
- Pass a mounted adaptive dock to `mountTabSearch(bar, dock, options)`. Keep the dock directly inside `[data-gl-tab-rail]`. Use the full app as the adaptive container so height checks see the available space. Send `search.layers` to the surface once. These already include the tab lens.
- If suggestions move when the keyboard closes, pass their container as `results` in the same document or shadow root as the bar. Use native buttons for the choices. Search keeps the input focused during a primary press on an enabled choice, so the keyboard stays in place until the click. Handle that click and call `search.close()` to finish. Scrolling or cancelling the press leaves the query intact.
- `search.select()` follows the activation option. The default `"select"` leaves the keyboard down until the user taps the field. `"focus"` goes directly into editing. Call `search.focus()` from a user gesture for immediate keyboard access. `search.close()` returns to the tabs. Your input owns the query and selection throughout.
- Listen for `onChange(stage)` or read `search.stage` for `"tabs"`, `"selected"` or `"editing"`. Read `search.progress` and `search.editing` for motion, including a small overshoot in the first value. `layout: "automatic"` switches at 700 CSS pixels of bar width. Use `"compact"` to keep the folding layout.
- In the wide layout, the selected tab’s highlight travels to Search. The trailing button expands to a 280 × 44 field. During expansion and return, the glass briefly grows to 53 px tall while the input stays 44 px tall. Tap outside it or Tab to another control to restore the row while keeping your query. Set `wideClose: true` for an adjacent Close button. The compact field always provides Close. If your app calls `search.close()` after a blur, focus returns to Search. If a visible tab or another editor already has focus, it keeps focus. This works inside shadow roots too.
- With Reduce Motion on, pressing another tab shows the highlight immediately under your finger. Drag to preview a different destination. Lifting on an enabled tab selects it. Cancelling restores Search. The [browser test](../../site/scripts/test-search-reduced.mjs) checks both text directions with the glass and solid indicators.
- Set `spring.duration` in milliseconds and `spring.bounce` in the range 0 to less than 1. Opening defaults to 400 ms and 0.09. After the compact field settles, Back uses 260 ms and 0.18 if the field has not entered editing. Close after editing uses 360 ms and 0.09. A reversal keeps the current velocity. An explicit duration overrides all three periods, and a supplied bounce applies in both directions. Zero duration and Reduce Motion settle immediately. Call `search.destroy()` before destroying the dock. See the [application code](example/explore.mjs) for choosing a result and drawing custom symbols.

During the [first 40 ms of Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/routing/README.md), a second tap on the moving field enters editing, including where it overlaps Back on a tablet. During expansion, Back and Close accept presses once visible. Escape during a hold on either of those buttons cancels the press and dismisses Search once. Releasing the button cannot change the destination.

On a phone, [reopening Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-refocus/README.md) as the keyboard leaves keeps the editor moving vertically until the keyboard returns. Keep the same input mounted and let the controller handle viewport changes. A hardware keyboard can leave Search at the bottom of the screen.

If your app disables the Search field during an edit, a tap outside the field or Tab to another input [restores the tablet destinations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/disabled-exit/README.md). The query survives. Search remains unavailable until you enable it again. Use `node site/scripts/test-search-disabled-exit.mjs` from the repository root to exercise this path with ordinary and reduced motion.

During [tablet keyboard dismissal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/dismissal/README.md), a tap can catch the moving field before the tab row reappears. Once the row starts to return, tap any other destination to leave Search. The returning Search controls accept a new touch after the field contracts. Keyboard commands and mouse clicks remain available independently.

On a wide dock, touching a destination while Search is selected lifts the lens from the Search button. Hold your finger down through a long switch to see the lens stay narrow in motion, widen on arrival and contract around the label. The trailing edge starts moving inward while you hold. Slide across two tabs and reverse. The lens carries that contraction into the drag and the current page stays open until you lift over an enabled tab. [Inspect the two turns](../../docs/agent-inspection.md#diagnose-a-delayed-search-lens). A keyboard action during the hold takes ownership. Escape cancels the held destination first. Tab enters the editor and Space or Enter on Back returns to the previous destination. A later finger lift cannot change the selection or take focus back.

### Magnify labels under a moving tab

For a complete mount and cleanup example, see [Web tab motion](../../docs/integration.md#tune-web-tab-motion). To inspect press and release, [compare the same gesture with SwiftUI on Mac](../../docs/integration.md#compare-tab-motion-on-mac). The comparison shows the measured bar and lens bounds over recorded frames.

Import `tabDockLayers` from `@cloakyard/glassloom` and load both layout.css and editor.css. Keep one short label per button. For icons, wrap the text in a span and draw the same SVG symbol in `paintIcon(ctx, tab, selected)` using a 24 × 24 coordinate system. [Field Notes](example/editor.mjs) shows both outline and filled paths.

If a label wraps, a visible SVG has no painter or the user requests increased contrast, the entire row keeps its browser-rendered labels over the glass. The lens still moves. Magnification resumes when the row fits and its symbols can be drawn. Check both the initial font and the loaded webfont at 200% text size.

```js
let surface
const dock = mountTabDock(tabs, {adaptive: {container: editor, invalidate: () => surface?.invalidate()}})
surface = mountSurface({...options, layers: tabDockLayers(dock)})
```

The lens responds to small horizontal movements before the gesture locks. The buttons stay in place. The finger’s release position chooses the tab, even if the lens is still catching up.

Touch uses a short tracking spring. Set `adaptive.spring.followDuration` in milliseconds to adjust its response. The default period is 190 ms on phone and short bars or 215 ms on tablet and wide bars, capped at `duration`. An explicit period applies to both layouts. Set it to zero for immediate tracking. On a single jump from rest, the lens trails the resisted grip by at most 12 px or 15% of the starting width, whichever is smaller. As it gains speed, that limit can rise to 44 px or 60% of the starting width, whichever is smaller. Mouse and pen track directly.

On a phone, each magnified symbol stays centered over its label as the bar spreads. The rim can cross two symbols at once. Only the parts inside the lens carry the accent. On a tablet, the whole destination label changes color. A fully raised tablet lens reuses the lettering until the destination or appearance changes.

The press spring adds 3 px per edge by default. The table shows the additional expansion at full lift. With a mouse the zoom peaks at the center of each tab and falls to 1× between tabs.

| Input and layout | Extra width | Extra height | Bar spread | Zoom |
| --- | --- | --- | --- | --- |
| Touch or pen, phone or short | 15.5–26% | Up to 14 px, capped at 25% | 5% | 1.17× |
| Touch or pen, tablet or wide | Up to 16 px, capped at 21% | 11.5% | 6.6% | 1.015× |
| Mouse | 0 | 0 | 0 | Up to 1.14× |

The bar widens around its center as space allows. The touch lens follows the expanded bar. On a phone the plate also grows by up to 1.5 px above and below the buttons.

Flick toward the end of the bar and lift. The remaining motion briefly widens the lens and shifts its rim toward the stop. A faster switch spring can hold the trailing edge back at first. The marker stays inside the bar and the hit targets stay fixed. Pause before lifting to let the motion dissipate. Catching the lens mid-flight carries its deformation into the next press.

Drag just inside a wide tab and release. Magnification falls as the lens slides to the center. The selection fill follows the shrinking rim, even when the bar underneath it compresses. A second touch catches the moving lens. On phones, `tabDockLayers(dock, {selectionOutset: 4})` lets the resting selection extend up to 4 CSS px per side while leaving 4 px at either end of the bar. Set it to zero to match the button width.

Use `adaptive.spring.plateDuration` and `plateBounce` to tune the bar’s return. The period defaults to `duration` (350 ms) and the bounce to 0.35. Explicit `releaseDuration` and `releaseBounce` also apply to the plate unless overridden. A custom `bounce` applies when neither bounce override is set. Set `plateBounce: 0` for a smooth return.

For custom rendering, `dock.plateLift` measures the spread from rest (0) to fully pressed (1). A brief negative value down to −0.15 indicates compression. Touch and pen drive this value. Reduce Motion resets it to zero.

To tint the whole glass bar, set `--gl-tab-wash` on the tab or picker wrapper. Add `--gl-tab-pressed-wash` for a second color at full lift. Touch and pen blend the two colors as the lens rises and settles. Mouse input and Reduce Motion keep the resting color. Use canvas colors that work in `color-mix(in srgb, …)`.

During a moving touch release, the top and bottom of the lens can remain raised after its sides have settled. The default response depends on the ratio between the switch and press periods. At intermediate speeds the two responses share the remaining motion and their release periods move closer together. An explicit `releaseDuration` sets the period for both axes. A second touch catches both springs at their current height and speed.

Use `dock.verticalLift` for the optical height and `dock.lift` for the width and magnification. Both range from 0 to 1. The positive part of `dock.strain` contributed by the release pulse is available as `dock.releaseStrain`. For the pulse alone, multiply that fraction by `1 + dock.edgeRate` to get the vertical compression before applying the default elasticity. This signed rate ranges from −1 to 1. The leading edge compresses the lens on arrival and lets it rise while still wide. These values leave hit testing unchanged.

Drag across unequal tabs and pause. The touch lens keeps resizing from its visible width. Crossing a divider sets the new target width, even for a long label. During a quick reversal, both finger speed and lens speed determine how far the lens can trail. At either end the outer edge stays on the rail while the inside edge catches up.

Set `adaptive.spring.widthDuration` in milliseconds to tune the resize spring. The default period starts at the shorter of 300 ms and `duration`. A width change larger than one tab height stretches that period proportionally, up to twice the base period. An explicit period disables this scaling. The spring uses `bounce` and stops on reaching the target. Zero changes width immediately. Mouse, pen and touch with `followDuration: 0` use position alone. To specify the transition distance on any input, set `widthTransition` to a fraction above 0 and up to 1. For example, `0.2` uses the middle fifth of the distance between centers and overrides `widthDuration`.

Pull beyond either end with touch or pen. The grip travels up to 5.5 px on phone and short layouts or 2.75 px on tablet and wide layouts. The bar stretches toward the pull and compresses on return. Button targets stay fixed. Set `adaptive.spring.edgeTravel` to override the grip limit in pixels. Zero stops at the edge and disables the pull.

The bar has its own `adaptive.spring.pullDuration` (the shorter of 300 ms and `duration`) and `pullBounce` (defaults to `bounce`). Set `pullDuration: 0` to keep only grip travel. The layer option `plateTravel` caps the width change in CSS pixels (default 3). Near the viewport edge the bar shares the available space between lift and pull. Leave a gutter on both sides to see it stretch. A custom renderer can read `dock.tension` for direction and `dock.flex` for compression or expansion, both from −1 to 1.

Pass `overhangX`, `overhangY` or `spread` as fractions to override the corresponding column for all inputs. For example, `tabDockLayers(dock, {zoom: 1.1, spread: 0})` keeps the bar still. On a touch tablet the plate is inset up to `plateInset` (4 CSS px) at the top and bottom. The resting plate keeps at least 44 px of height. The inset never shrinks the hit targets. Set `--gl-tab-selection` to a canvas color for the resting capsule.

For a 44 px plate with 44 px buttons and a 36 px selection, set `--gl-tab-height: 44px`, `--gl-dock-padding: 4px`, `--gl-dock-radius: 22px`, `padding-block: 0` and `--gl-tab-face-inset: 4` on the dock. The inset is a unitless count of CSS pixels per side. It defaults to zero and clamps at a quarter of the button height. Use `plateInset: 0` and `selectionOutset: 0` for the glass layers. [Aperture](../../site/src/aperture/style.css) applies this to navigation and both radio groups. The visible face can grow on press without shrinking the keyboard or touch target.

On wide touch docks, the lens can narrow during a sweep and open as the finger slows down. Its spring carries the motion through a reversal. [Inspect both directions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/timed/README.md) with 100 and 200 ms pauses. A custom `switchShapeDuration` keeps the original velocity response. The read-only `dock.sweep` combines signed drag and switch motion from −1 to 1 and returns to zero during a hold. The layer uses `dock.strain` to vary the width by up to 10%. It combines the response to the drag with the signed switch rebound. Set `elasticity` explicitly on `tabDockLayers` to use `dock.deformation` instead. This stretches the lens in either direction of travel and compresses it at a resisted end. The maximum is 0.25. Zero disables the layer’s extra scaling.

When a finger touches a different tab, `adaptive.spring.phoneSwitchDuration` controls travel on phone and short layouts (90% of `duration`, normally 315 ms). `adaptive.spring.tabletSwitchDuration` controls tablet and wide layouts (45%, normally 157.5 ms). Set either period to zero for immediate placement on that layout. Keyboard and pen switches use `duration`. Drag tracking and the initial press keep their own timing. The ratio between the switch and press periods influences how the lens settles. A faster switch takes longer to unload after a steady hold. Set `releaseDuration` to choose a fixed period for the release.

On a tablet or wide layout, tap a different tab and lift quickly. If the switch outruns the press, the lens keeps widening after lift, compresses and settles. A second touch picks it up at its visible size. The return uses the motion at lift even if the browser skipped a press frame. The same motion applies when you return from Search by tapping a tab. Set `adaptive.spring.releaseDuration` to choose a fixed return period and skip the extra rebound. Reduce Motion skips the spring.

On the selected tab, a horizontal drag starts after 3 CSS pixels. On a new tab it takes 6 CSS pixels, so a small movement keeps the switch animation running. Until the drag starts, vertical travel cancels the press when it exceeds 6 CSS pixels and is greater than horizontal travel. The [same rule](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/web-grip/README.md) applies when the browser combines movements or sends the last position at lift.

Press and hold a different tab to see the outline settle after the center arrives. A new press widens the lens in either direction on phone and tablet, including in right-to-left layouts. The optical center briefly passes the grip as the trailing rim contracts, then returns to the grip. Both layouts use a period of 150% of `duration` for this movement. The outline spring period defaults to twice `duration` on phone (700 ms) and 130% of `duration` on tablet (455 ms). Set `adaptive.spring.switchShapeDuration` to override all three periods in milliseconds. Zero disables this response while preserving drag feedback.

The phone lens briefly compresses on both axes at pickup. The compression fades as the lens opens and reaches zero before the rebound. Set `tabDockLayers(dock, {switchCompression: 0})` to keep only the stretch. The default is 0.035 and the range is 0 to 0.1. An explicit `elasticity` replaces both effects. Custom painters can read `dock.compression` from 0 to 1 separately from the signed `dock.sweep`. Neither changes the hit targets.

For a tap or keyboard switch, `settleWidth` controls the magnifier’s rise and landing distance as a fraction of the destination width (default 0.16). A finger or pen can catch a moving selection at its visible width and zoom. After a drag, the release spring controls magnification independently of the distance still to travel.

`edgeDepth` limits how far the rounded ends pull lettering inward. It defaults to 10 CSS px on phone and short layouts and 7 CSS px on tablet and wide layouts.

Press a tab over contrasting artwork. While its top and bottom edges sit close to the bar, the lens bends light back into the bar. As those edges lift clear, they pick up the exposed artwork. `tabDockLayers` uses the current painted height throughout the press, drag and return. The hit targets stay in place.

On touch, the upper and lower edges separate colors in opposite directions. The center stays sharp. Set `dispersion` from 0 to 1 (default 0.75 for touch and pen, 0.2 for a mouse). Zero keeps magnification and refraction without the color split.

In dark appearance on phone and short layouts, the bright rim softens as soon as the finger or pen lifts from a drag. `tabDockLayers(dock, {releaseHighlight: 0.2})` sets the fraction of the reflection retained during that return. Use 1 to keep the pressed highlight or 0 to remove it. This setting leaves the zoom and the tablet rim unchanged.

Keep both layers mounted until the motion settles. Pass `enabled: () => false` for the ordinary indicator. Invalidate the surface after changing the setting. Destroy the surface before the dock.

### Configure an editor

Share the same breakpoints across the layout, sidebar and dock. Each controller reads its settings at mount. Import `editorDefaults` from `@cloakyard/glassloom` to inspect the defaults. Overrides are local to one editor.

```js
const ui = {container: editor, breakpoints: {tablet: 760, wide: 1100}}
const layout = mountEditorLayout(editor, {...ui, writing: true})
const tools = mountIconRail(editor, {...ui, items, icon, strings, onChoose, delay: 240})
const dock = mountTabDock(tabs, {adaptive: {
  ...ui, showTogether: true, fallbackFocus: titleField,
  spring: {duration: 420, reversalImpulse: 0.12},
}})
```

| Setting | Default and behavior |
| --- | --- |
| `breakpoints` | Positive CSS pixels. Short layout takes priority at width ≥ `shortWidth` (520) and height ≤ `shortHeight` (560). Otherwise `tablet` (700) and `wide` (1000) are minimum widths. Keep `tablet < wide`. |
| `adaptive.spring` | `duration` is the spring period in ms (350). Zero or Reduce Motion skips all tab animation. `reversalImpulse` (0.16) sets the return speed as a fraction of the non-overshooting limit, from 0 to 1. `velocityWindow` (40 ms) smooths drag speed. A flick after a hold carries momentum. Pausing before release lets it fade. Set the window to zero to release from rest. |
| `adaptive.spring.lift`, `adaptive.spring.bounce` | `lift` adds 0–4 CSS pixels per edge while pressed (3). Set it to zero to disable the effect. `bounce` controls the press spring (0.25, from 0 up to but excluding 1). Travel between tabs stays smooth. |
| `adaptive.spring.minimumLift`, `releaseDuration`, `releaseBounce` | A tap sustains lift for up to 72 ms by default, capped at a quarter of the travel period. After a touch drag or a hold lasting at least one press period (65% of `duration`), the base release period is 95% of `duration`. It can stretch to twice that period on a steady hold with a fast switch spring or a moving release at the edge with a slower one. A pen drag uses 80%. Quick taps and other releases use 65%. Release inherits the press bounce. Override either independently. Selection commits immediately. |
| `dock.lift` | Read the current lift from 0 to 1 in the layer's material callback. It follows the spring through release, including quick taps, and stays at zero with Reduce Motion. |
| `adaptive.fallbackFocus` | An element to focus when the dock disappears while focused. Both panes open first. If the element cannot receive focus the dock tries the selected pane and visible controls. |
| Material | Pass [shared profiles](#tune-a-shared-glass-profile) to the surface. Use CSS for text, solid controls and the overlay painted over live glass. |

Set `--gl-editor-rail-width` (minimum 60px), `--gl-editor-inspector-width` (wide layout), `--gl-editor-dock-width` (default 264px) and `--gl-editor-icon-size` on the container. The compact search button keeps its 44px target. For colors, the `--gl-editor-` prefix accepts `face`, `live-face`, `text`, `focus`, `boundary`, `line`, `selected` and `tint`. Set shared colors on `:root` or the shadow host to include the detached search dialog. Check contrast in both appearances.

For a custom animation, import `createSpring` from `@cloakyard/glassloom`. Call `createSpring({duration: 350, bounce: 0.15}).sample(from, to, velocity, elapsed)`. Both times are in milliseconds. Bounce defaults to zero and must be at least zero and less than one. On interruption, pass the returned `value` and `velocity` (units per second) into the next spring and restart its clock. Set duration to zero when the user prefers reduced motion. The dock uses a constrained smooth spring so the indicator stays within its track.

Resetting a draft to its committed value restores the host preview through `onCancel` (or `onPreview` when omitted). Resetting a committed change calls `onCommit` once. Opening search with `tools.open()` and dismissing it preserves the draft and selection even with blur commits enabled.

### Morph a lens

The [drag example](../../examples/morph/README.md) uses the same [outline response](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/morph/README.md) as Glass Studio. Import `createGlassMorph` from `@cloakyard/glassloom`. Keep one instance for each lens. Sample when the target changes and at each paint until `active` is false.

```js
const outline = createGlassMorph();
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const sample = shape => outline.sample(shape, performance.now(), reduced.matches);
sample({width: 240, height: 96, radius: 48});
const frame = sample({width: 144, height: 144, radius: 72});
```

Use `frame.width`, `frame.height` and `frame.radius` for both the DOM hit area and the layer. Coordinates are CSS pixels, time is monotonic milliseconds. On reversal call the same sampler with the new destination. To hold the current shape, pass the last displayed frame as the target and `true` as the third argument. Resume with the requested target on release. A missing or nonfinite length, nonpositive size or nonfinite time throws a `RangeError`.

### Limit backdrop uploads

In plain JavaScript call `surface.setLayout({layers, scrollSource, maxBackdropPixels})` to replace the ordered layers, scroll listener or pixel budget in place. Omitted options stay unchanged. Pass a fresh array for layer changes. The surface disposes removed layers and keeps shared ones. Reordering the same controls or changing a finish on the same element keeps its content and border size observers. Pass `pixelRatio: undefined` to resume display tracking. Layout changes retain permission to paint. [Revoke artwork](#revoke-artwork-before-switching-files) before changing files.

Pass `overlay: true` to `mountSurface` when the source canvas always paints an **opaque** background and stays visible directly under the glass canvas. Give both canvases the same CSS size, position and transform. Put text and controls above them. Keep the default for transparent artwork, hidden sources or when the glass canvas alone must contain the whole frame.

The renderer uploads the area sampled by the lenses, including space for refraction and blur. Keep `backdropKey` stable while the artwork stays the same. A moving lens can then upload one or two exposed strips and reuse pixels on a short reversal. A large jump or a new key can require the full sampling area again.

For distant controls, the renderer can split the upload across a horizontal or vertical gap. It takes this path when the split saves at least half the pixels and at least 64 KiB of RGBA data. The two regions share one texture. When both controls move, Glassloom can refresh [two narrow strips](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-bands/README.md) if they cost at most half as many pixels as both complete regions. Stronger blur or a new control in the gap can bring them back together.

WebGL 2 normally draws straight to the canvas. Before drawing an overlapping lens, it copies the lower glass into the sampling texture. Joined circles use a second full-size texture to preserve their contour. An empty overlay needs no upload.

If WebGL rejects a cropped transfer or an overlay operation, Glassloom retries once using a full upload and the second texture. That renderer keeps this path for future frames and can still reuse the lower glass during drags. A denied source, lost context or allocation failure skips the retry.

In the [overlay replay](../../site/scripts/test-overlay-consumer.mjs), a toolbar and bottom dock over a 390 × 740 photo requested 67,132 pixels per artwork change, down from 288,600. Moving the dock two pixels requested 4,448 pixels. Moving it back requested none. The [browser results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json) count requested pixels on WebGPU and WebGL 2. Transfer time depends on the browser and device.

### Measure the editor

With the site Playwright dependencies installed, run this from the repository root. Point the command at a generated directory or the extracted `glassloom-web` folder.

```sh
node site/scripts/measure-editor.mjs ./volume-demo --software --full
node site/scripts/measure-editor.mjs ./volume-demo --software
```

The first run uses the full frame. The second uses the overlay. At 390 × 740 in Chromium with SwiftShader, WebGPU and WebGL 2 requested the same pixel areas for these operations.

| Operation | Full frame | Overlay |
| --- | ---: | ---: |
| Artwork uploaded for a 48-step pan or zoom | 13,852,800 | 1,600,992 |
| Artwork uploaded to set up the second lens | 288,600 | 33,354 |
| Lower glass copied to the canvas per drag submission | 288,600 | 16,080 |

Read `setupPixels` separately from `uploadedPixels` during motion. The last row uses WebGPU texture copies (`copyPixels`) or WebGL 2 presentation copies (`blitPixels`) divided by `submissions`. With unchanged artwork both modes needed zero uploads during the drag. The DOM highlight needed zero glass submissions.

Remove `--software` to test Chromium’s default renderer. Check the adapter before reporting hardware results.

For the 1080p and 4K toolbar study, see [Measure frame times](../../docs/integration.md#measure-frame-times). It uses the same script with `--frames=24` and a full source checkout.

The p95 frame interval, intervals over 25 ms and JavaScript heap samples describe this run. Measure physical presentation, dropped frames and GPU memory separately with device tools. [Editor checks](../../site/scripts/test-editor-consumer.mjs) cover interrupted edits, package upgrades and graphics loss. The cache and service worker exist only in the isolated test. The [layout checks](../../site/scripts/test-editor-layouts-consumer.mjs) exercise photo, PDF and writing controls at 31 sizes in both appearances. Run `node site/scripts/test-web-consumer.mjs` with the site’s Playwright browsers installed to check all three engines.

### Revoke artwork before switching files

An opaque control can still paint its background. Call `surface.setBackdrop(null)` **before** replacing an image or entering a protected tool. This drops the painter and key, clears the source canvas and hides the glass. Controls and focus remain mounted.

```js
surface.setBackdrop(null)
photos.clear() // If photos is a createAsyncImage controller.
```

`photos.clear()` cancels an outstanding load and forgets the image, key and error. A late completion cannot replace the next photo. Use `photos.cancel()` only when the previous image should stay visible. If your app owns an `ImageBitmap`, close it after revoking the surface.

If a callback revokes artwork, return from it immediately. Glassloom stops the remaining layers, profile lookups and label reads for that frame. It clears any pixels a synchronous backdrop painter writes before returning. The solid fallback keeps your last displayed overrides without calling `appearance` or `increaseContrast` again. Browser-controlled colors follow the current appearance and contrast, even when a preference listener revokes artwork before the next frame. Cancel app-side decodes separately and check the document identity before binding their results.

After authorizing a new viewport-sized preview, pass `surface.setBackdrop({paintBackdrop, backdropKey})`. The first frame repaints even when the key matches the old file. For PDF, résumé and private fields, use a procedural background or leave the source revoked. Never give the renderer the document, export pixels or a private foreground layer.

### Adapt glass to the backdrop

The [sampler](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-reuse/README.md) reuses measurements for fixed controls on the same keyed painting. Change the backdrop key whenever the artwork changes. Omit the key for an unkeyed live feed. Text elements covering the same pixels share the scan but keep their own contrast history.

Use `setAdaptiveMaterial(true)` once at startup to let each glass control follow the artwork directly behind it. The default is off. A floating control over a bright page uses light glass with dark ink. The same control over a dark photo uses dark glass with light ink. Neighboring controls can make different choices. The page's own appearance and artwork stay unchanged.

Load `layout.css` for inherited text and `currentColor` icons. Import the functions from the same build. The [scrolling example](../../site/src/luminance/app.mjs) uses real buttons, a switch and a picker. From the repository root, run `npm --prefix site run build:luminance` and open `target/Adaptive Glass.html`. Scroll in either direction or use the arrow. Turn the switch off to compare with fixed dark glass. Try the same movement in Clear, Regular and Frosted.

```js
import {editorLayer, mountSurface, setAdaptiveMaterial} from "@cloakyard/glassloom";

setAdaptiveMaterial(true);
const surface = mountSurface({
  art, canvas, shader, paintBackdrop, scrollSource: window,
  layers: [
    editorLayer(toolbar),
    {...editorLayer(lens), adaptiveMaterial: false},
  ],
});

surface.setLayout({adaptiveMaterial: false});     // Pin this surface.
surface.setLayout({adaptiveMaterial: undefined}); // Inherit again.
```

- The document setting updates both mounted and future surfaces. For an iframe, pass its document as the second argument. Use `setAdaptiveMaterial(false)` to disable it.
- An explicit `adaptiveMaterial` boolean on `mountSurface`, `setLayout` or React’s `useEditorGlass` overrides that default. A boolean on a layer takes precedence over the surface. The ordinary `appearance` still controls the backdrop painter and fixed layers.
- Use `surface.invalidate()` when your artwork changes. For a scrolling painter with a `backdropKey`, include the scroll position in that key. With an unchanged key, moving controls reuse a single cached sample grid. The optional probe reads one 64 × 64 sRGB copy of the app’s backdrop per new painting, shared by every adaptive layer. It can introduce a synchronous transfer on live video. Disabling the option avoids this read.
- For a live layer, `material` and `present` receive the same resolved `dark` value. When two layers share an element and use different policies, read the callback value for each layer. The target receives `data-gl-tone="light"` or `"dark"` while active. Use this attribute for custom tints or hard-coded label colors. While waiting for GPU samples, labels follow the closest rendered plate through slots and shadow hosts. For `tabDockLayers`, set the override on the plate. Its lifted selection follows the same tone. Forced colors, opaque rendering, revocation and disposal restore the host styling.

The sampler averages linear relative luminance at 11 points inside the visible plate. A new plate starts dark below 0.101. A dark plate switches to light at 0.103 and a light plate switches back below 0.099. The band between thresholds keeps small background changes from flipping the glass and ink back and forth.

All 11 points must be opaque. If even one is translucent, the plate returns to the host appearance and forgets its previous choice. Neighboring plates keep their own history. A lifted lens also returns to the host appearance if its plate disappears. When complete samples return, the plate starts at 0.101 again. For artwork with transparent areas, paint the intended background behind it on the source canvas before sampling.

The [browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-history/README.md#partial-artwork-and-missing-samples) needed one canvas read for 120 draws of the same fully transparent keyed artwork. A small detail can still fall between samples. The rendered glass has its own brightness. Combine with [automatic label contrast](#adapt-text-to-the-glass) for mixed images and check the smallest type against your actual backgrounds. See the [measurements and limitations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/material/README.md).

### Adapt text to the glass

In **Try the glass fader**, enable **Automatic text contrast**. Move the slider to Clear, choose **Switch background**, then try Frosted. Glassloom selects black or white for each label independently. The default leaves your CSS alone.

```js
const labels = panel.querySelectorAll("[data-gl-label]");
const surface = mountSurface({
  art, canvas, shader: loadShader, paintBackdrop,
  layers: [shapeLayer(panel)],
  adaptiveForeground: () => checkbox.checked && labels,
});
checkbox.addEventListener("change", surface.invalidate);
```

Pass an array or NodeList for specific text, or `true` to color each visible layer target. A function can return either setting or `false` on each draw. Invalidate after moving text or changing the setting, class or host color. Use `surface.setLayout({adaptiveForeground: newLabels})` to replace the targets without rebuilding the renderer.

With both adaptive glass and `adaptiveForeground` active, a `gl-legible` label can use the current artwork sample while the GPU measurement is pending. Load `layout.css` and apply the class to the text span itself. A temporary solid backing may appear on a mixed photo, including under Frosted. See the [moving photo comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-motion/README.md).

In React, pass label refs to `useEditorGlass`. For a label that crosses bright and dark areas, load `layout.css` and add `gl-legible` to the text itself.

```tsx
const title = useRef<HTMLSpanElement>(null);
useEditorGlass({
  art, canvas, layers: [panel], backdrop,
  adaptiveForeground: enabled && [title],
});
return <div ref={panel}><span className="gl-legible" ref={title}>Exposure</span></div>;
```

Keep the panel transparent so the label sees the sampled glass. If neither black nor white reaches 4.5∶1 across the samples, `gl-legible` adds a contrasting solid backing without resizing the label. Remove the class for color changes alone. Leave `data-gl-contrast-backing` to the renderer. It clears the backing when contrast improves. Opaque mode, forced colors, suspension, revocation and teardown restore your latest inline color and priority. In React, call `invalidate()` on the returned controls after a style or position change if the hook inputs stay the same.

WebGPU and WebGL 2 read the rendered glass asynchronously. Glassloom chooses the stronger minimum contrast in linear sRGB and keeps the previous color when both choices reach 4.5∶1.

- Ordinary targets use five points. A whole panel can miss small details under a word. See the [before and after captures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/web/README.md).
- For `gl-legible`, Glassloom checks all opaque pixels in the visible text box up to **64 KiB per distinct box**. Use the canvas resolution. Round each row of four-byte pixels up to a multiple of 256 bytes and multiply by height. Both backends use the same limit. Larger boxes fall back to five points.
- Keep each span close to its text. Identical boxes share a GPU transfer and a contrast scan. Each label retains its own style and ink choice. WebGPU can pack equal-height boxes side by side to share row padding. WebGL 2 reads tightly packed rows. Both reuse one buffer per surface and release it on suspension, solid fallback, revocation, teardown or opt-out.

With a stable [backdrop key](#reuse-an-unchanged-backdrop), moving a label or dragging a lens over it only resamples the affected labels. Glassloom checks both the covered and uncovered pixels, including changes that reach a label through another lens. In the [two-label replay](../../site/scripts/test-foreground-consumer.mjs), ordinary labels needed 40 bytes initially, 20 when one label moved and zero across four moves between labels. A 240 × 64 pixel `gl-legible` span used the full padded budget. At 65 rows it returned to five points.

For a fixed set of recurring backgrounds, enable `foregroundHistory: true` alongside `adaptiveForeground` in `mountSurface`, `setLayout` or `useEditorGlass`. For example, the [strength demo](example/app.mjs) uses `backdropKey: () => reverse` for its two gradients. A measured background can restore the text color and backing in the same draw without another GPU read.

**Use immutable keys.** Each key must always describe the same pixels for a given size and appearance. Use a boolean, a finite number or a string up to 256 code units. Give edited artwork a new revision key. For live video or an animation that never repeats, leave history off. Reusing a key for different pixels can apply an outdated color.

The surface remembers the last 16 complete measurements in insertion order. The glass layers, resolution and ordered label sample coordinates must match. A miss uses ordinary asynchronous sampling. Image layers, custom edge painting and sets above 64 layers or labels skip history. Turning adaptive text or history off clears the measurements. See the [first and repeated passes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/web/README.md#revisiting-the-same-backgrounds).

Provide a legible initial color and check real text at the smallest supported size. Five points cannot cover every stroke. During [rapid changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/web/README.md#during-motion), the previous color and backing can persist until a read completes. For critical text over continuously changing video or a drag, use a fixed contrasting text and backing pair for the duration.

A stalled read restores the original styles after two seconds and stops polling. If a newer history match has already supplied the colors, it keeps them. The next invalidation can sample again. Set `foregroundTimeoutMs` on the surface, `setLayout` or the React hook to change the deadline for subsequent reads. Zero disables the deadline.

### Reuse an unchanged backdrop

When you move a slider over a photo, the glass can change on every frame while the photo stays the same. Pass a `backdropKey` function to `mountSurface` so the renderer can reuse the artwork. The [slider demo](example/app.mjs) uses `backdropKey: () => reverse`. Choosing **Switch background** toggles `reverse` and calls `surface.invalidate()`. Changes in canvas size or appearance trigger a repaint automatically.

For a music player, use the decoded cover image as the key. In this example `art`, `canvas` and `target` are the background canvas, output canvas and player panel. Each new cover is a separate image.

```js
let cover = initialCover;
const surface = mountSurface({
  art, canvas, target, shader: loadShader,
  backdropKey: () => cover,
  paintBackdrop(el) {
    const ctx = el.getContext("2d");
    ctx.clearRect(0, 0, el.width, el.height);
    ctx.drawImage(cover, 0, 0, el.width, el.height);
  },
  material: () => ({radius: 24, strength: slider.valueAsNumber / 100}),
});
slider.addEventListener("input", surface.invalidate);
function showCover(decodedImage) {
  cover = decodedImage;
  surface.invalidate();
}
```

The host checks the key on each scheduled draw using `Object.is`. Call `invalidate()` when the key or lens changes. If you edit pixels in place, use a revision number and increase it after each edit. For live video or a moving background, omit `backdropKey` or return `undefined` while it moves. Otherwise a stable key can leave stale pixels on screen.

For a fixed toolbar over a scrollable editor, pass the scrolling element as `scrollSource`. The surface listens for scrolling on that element and in nested panes, including panes inside a shadow tree. After moving a control to another shadow tree, call `surface.setLayout({layers: [...layers]})` to update the scroll listeners. It watches both content and border sizes, so padding can move an inner lens or enlarge the outer glass without a manual update. Notifications in the same frame share a geometry check. If the keyed artwork, clips and all glass layers still match, both renderers can keep the displayed frame. A moving label that needs new samples still triggers a draw. Include the scroll offset in your key if scrolling changes the artwork.

The surface also watches visual viewport scroll and resize events and virtual keyboard geometry changes. A keyboard can move a field without resizing the field or the window. These listeners stay active even with `scrollSource: null`. For a stationary backdrop, supply a stable key so a redundant keyboard notification can reuse the displayed frame. Without a key, each scheduled draw asks for the backdrop again.

The surface follows CSS transitions and keyframe animations that start on a mounted lens or its wrapper. For example, a press can scale a button while its corners round off. Releasing midway reverses the motion without a separate animation loop. Opacity and color changes alone do not request geometry frames.

Call `surface.invalidateLayout()` when you move a layer without a browser geometry event, including each step of a script-driven transform. The React hook exposes the same method. Both remeasure the layers and can reuse the displayed frame under the same conditions as scrolling. Field Notes and the React starter use this for layout changes.

Use `surface.invalidate()` when you need a fresh frame, for example before a capture. It takes priority over a scroll or layout update in the same frame. The [overlay replay](../../site/scripts/test-overlay-consumer.mjs) checks this with two overlapping lenses and compares changes against a full repaint.

### Move a lens over a stationary panel

In [Glass in motion](https://glassloom.cloakyard.com/showcase/interaction/), select **Lens** and drag the smaller lens over the lettering. The sun stays still. Switch to **Sun** to move the artwork under both layers. Each control remembers its position.

For the same effect in your app, supply the panel first and the moving lens last in `layers`. Use a stable `backdropKey` for the artwork. Call `surface.invalidate()` when the lens moves. The renderer checks which layers can share a snapshot and handles reuse automatically.

- Independent lenses can share the original artwork immediately.
- With [overlay mode](#limit-backdrop-uploads), the first draw saves the lower glass within the sampled area. The next draw can restore just the visible lower panel and draw the moving lens on top.
- With a full frame, the first draw saves the lower glass across the canvas. The first move can reuse it, even if the upper lens moves beyond its original position.
- If a lower panel moves, changes appearance or loses a layer, the overlay can [restore the affected area](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/repair/README.md) from the original artwork and redraw the glass. This works on WebGPU and WebGL 2 with a stable `backdropKey`. Keep incrementing the key when the underlying photo or frame changes.
- A different artwork key or canvas size invalidates the stored composition. Layers that paint directly into the backdrop, including scroll edges, always get a fresh base.

For a static symbol, return `{foreground: symbols, foregroundKey: true}` alongside the radius and strength in each layer’s material function. The [overlapping toolbars](https://glassloom.cloakyard.com/showcase/layers/) use keyed artwork. Layers on the same surface that use the same canvas and key share one upload and one texture. Each layer keeps its own placement. Two canvases with the same key stay independent.

For in-place edits, give every user of that canvas the same revision number as `foregroundKey`. Increment it before calling `surface.invalidate()`. Replacing or resizing the symbol canvas triggers a fresh upload. Resizing only the backdrop preserves the symbol.

For a narrow track, add a layer with its own bounds immediately before the thumb. Return `{radius: 0, foreground: trackCanvas, foregroundKey: revision, foregroundOnly: true}` from its material callback. The thumb refracts the track over the panel beneath it. A standalone track also works in overlay mode. Both renderers blend translucent artwork with the supplied backdrop before the next lens samples it. Keep the backdrop in sync with the visible page and change the foreground key when the track pixels change.

For a live canvas, omit the key and invalidate the surface when pixels change. Each draw starts with fresh pixels. Within that draw, WebGPU uploads each live canvas once. WebGL 2 shares the upload until a different live source uses its scratch texture. Keyed symbols can appear between placements without breaking reuse.

Both renderers drop a symbol when its last visible layer disappears. Increasing frost can briefly keep two textures alive while the GPU copies the saved backdrop. Reducing frost reuses the larger texture while glass remains visible. With no lenses, a full frame keeps at most the unfiltered background. WebGPU can draw an unkeyed background straight to the canvas. Call `surface.destroy()` when removing the view.

In the [browser replay](../../site/scripts/check-backdrop-reuse.mjs), a keyed backdrop needed one paint and one upload as the lens went from Clear to Frosted at 1×. Changing frost on the upper of two overlapping panels preserved the lower panel. Both renderers matched a full repaint pixel for pixel in Chromium with SwiftShader.

| Work after warm-up | Full repaint | Reuse |
| --- | ---: | ---: |
| WebGPU filter passes for eight 4 px moves of a Frosted lens | 32 | 4 |
| WebGPU filter passes for a deeper blur inside an existing region | 4 | 1 |
| Background uploads for eight moves over a fixed panel, per renderer | 8 | 0 |
| Background uploads for eight strength changes with stationary scroll edges, per renderer | 8 | 0 |
| Image uploads for eight moves with artwork on both layers, per renderer | 24 | 0 |
| WebGPU draw calls for those moves, including filter passes | 64 | 16 |
| WebGL 2 draw calls for those moves | 32 | 16 |
| Image uploads for eight backdrop resizes with two fixed foregrounds, per renderer | 24 | 8 |

Both renderers still present every frame. The [recorded counts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json) measure commands. Use a device trace to measure frame time.

### Tune a shared glass profile

Run the showcase and open [Glass calibration](http://localhost:4321/showcase/calibration/) or open `calibration.html` from the offline build below. Start with Regular. Follow the orange line while you vary refraction. Use tonal steps to check the brightness change on neutral colors. For inactive windows the workbench selects the available SwiftUI backdrop automatically. It uses tonal steps at standard contrast and contours at increased contrast. Frosted compares against thick material over Regular glass.

**Increase contrast** switches the surface and reference together. The switch stays on when the browser requests more contrast. Saturation, rim width, highlight and halo use fixed values in this mode. Switching back restores your edits. The contrast setting stays out of saved profiles.

**Show difference ×4** displays four times the absolute difference in each color channel. Black pixels match. The areas outside the capsule and behind its text are excluded. All three scores use the original values out of 255. The shoulder score isolates the outer 2 pt within 19 pt horizontally of each join between the straight edge and a rounded end. Opaque output hides the scores. Color management can change the readings. The [automated shader replay](../../scripts/verify-web-glass.py) uses raw capture bytes.

**Save profiles** writes `glassloom.calibration`. Rust can read it with `text.parse::<GlassProfiles>()?.apply(cx)`. The desktop [calibration workbench](../../docs/integration.md#try-the-calibration-workbench) can edit it further. Load either a single v1 profile or paired v2 profiles. Invalid files leave both appearances untouched. Missing values take the framework defaults. The eight sliders edit only the selected appearance. Other settings, including those used only on desktop, survive the round trip.

In the [standalone app](example/app.mjs), add `GlassProfiles` to the existing module import. Pass the same object to every surface in the window. Each subscriber schedules a draw when a value changes.

```js
const profiles = new GlassProfiles();
const surface = mountSurface({
  art, canvas, target, shader: loadShader, paintBackdrop, profiles,
  active: () => document.hasFocus(),
  material: () => ({radius: 38, strength: .5}),
});
profiles.set("rim.width.scale", 1.05, "light");
profiles.set("frost.scale", .99); // Both appearances
const text = profiles.toString();
profiles.load(text);
surface.destroy(); // When the host view is removed
```

| Option | Behavior |
| --- | --- |
| `profiles` | The surface uses the selected appearance for all layers. Explicit finish values override the resolved values. The exported `glassParameters` lists each key, default and range. |
| `active` | Defaults to true. Supply a boolean or a callback. A callback also listens to window focus and blur. |
| `increaseContrast` | Pass `true` or a callback returning a boolean to request increased contrast across all layers. Call `invalidate()` after changing a callback input. The browser’s request for increased contrast always wins. Forced colors and reduced transparency still use solid output. |
| `appearance`, `pixelRatio` | Defaults follow the browser. The comparison sets the appearance callback to return `"light"` or `"dark"` and fixes the scale to 2. The scale is capped at 3. Call `invalidate()` when changing an external input. |
| `role` in a material | Choose `surface`, `button`, `menu`, `slider`, `switch` or `pull-sheet`. A group uses the surface role. The host supplies button `pressed` state and thumb `lift` from 0 to 1. Set `refracts: false` to disable displacement. |
| `magnification` | An optional center scale for a lifted `slider` or `switch`. The default of 1 preserves the existing lens. Use a finite value ≥ 1, for example `1 + 0.14 * dock.lift`. The lens samples layers beneath it, including foreground artwork. Place the track or symbols before the lens in the layer list. |
| `lensOpacity` | Fade a standalone `slider` or `switch` from the original pixels (0) to the full lens (1, the default). This includes the rim. Foreground artwork on the same layer stays visible. `tabDockLayers` handles the fade automatically. |
| `plateHeight` | Optional positive height in CSS px for a centered, circular `controlBevel: "tab"` lens. Use the supporting bar’s painted height. The upper and lower rays transition from the bar to the exposed backdrop as each edge projects 1 to 4 px beyond the bar. Omit for a fully exposed lens. |
| `plateWidth` | Optional painted width in CSS px with `plateHeight`. As a shallow tab projects past either end, that shoulder folds the backdrop into the glass over the first 5 px. The opposite shoulder continues to refract the bar. |
| `plateOffsetX` | Horizontal distance in CSS px from the lens center to the plate center, positive to the right. Defaults to zero with `plateWidth`. The touch dock tracks both centers during a pull. |
| `dispersion` | For `pull-sheet` this is a fraction of the bend (see below). For `controlBevel: "tab"` it blends from neutral (0) to full color separation (1). Each outer ray reaches up to 2 CSS px at the rounded ends. At the top and bottom the limit is the smaller of 80% of the bevel depth and 15% of the lens radius. Other single lenses use a maximum red-to-blue separation of 0 to 1 CSS px. The `lift.dispersion` profile defaults to 0.2 times the lift for sliders and switches. Ordinary panels, buttons and menus use `surface.dispersion` (default 0). Disabled for inactive and high-contrast rendering. |

For a clear sheet sliding over a live backdrop, add `editorLayer(panel, () => ({role: "pull-sheet"}))` to the layer stack. Give the panel a uniform CSS corner radius, move the full panel with a transform and call `surface.invalidate()` after each move. The host handles input and dimming. Keep labels and buttons above the sheet. Omit `strength`, `standard` and `bend`.

The sheet leaves the centre sharp. The inward bend covers up to `sheet.depth` (25 CSS px by default), capped at 1/16 of the width and 1/4 of the height. Within the outer quarter of that band, `sheet.dispersion` controls each colour’s offset from green as a fraction of the bend (0–1, default 0.8). Set `dispersion: 0` to retain the fold without colour separation. Increased contrast also removes the separation.

The [parameter generator](profile-schema.mjs) checks the Rust catalog whenever the standalone app builds. Run `node ports/web/profile-schema.mjs --write` after editing the catalog. The [native comparison](../../site/scripts/test-profiles.mjs) exercises 2,664 shader inputs across nine profiles, including group edge rounding and inactive windows. Run it on Linux with the prepared renderer checkout. For the browser replay, build and serve the showcase on port 4321 and run the last command from the repository root.

```sh
node site/scripts/test-profiles.mjs --native
npm --prefix site run test:calibration
```

#### Measure a saved profile

The [workbench replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/calibration.json) measures 36 combinations of material, appearance, window state, contrast and backdrop per renderer in Chromium on SwiftShader. For the light Regular contour chart at 2× it recorded interior and rim errors of 6.39 and 10.32 on WebGPU, and 6.38 and 10.31 on WebGL 2. Each pair measures mean absolute RGB difference from SwiftUI out of 255.

For a repeatable test with the original RGB bytes, run the command below from the repository root with the site dependencies, Playwright Chromium, Pillow and NumPy installed. Substitute a saved profile to check your own changes. The tool renders the same 24 frames on each backend, checks the existing thresholds and writes the settings and both sets of measurements to a new file. It refuses to overwrite recorded results.

```sh
python3 scripts/verify-web-glass.py --calibration evidence/web/profiles/regular.calibration --report regular-results.json
```

The optional [Regular profile](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/profiles/regular.calibration) adjusts the light halo and saturation, and the dark rim width, highlight and halo. The profile was tuned on the contour map and tonal steps. The default shader also used the shifted map. These [WebGPU results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/profiles/regular.json) use the same masks as the [defaults](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json).

| Regular at 2× with standard contrast | Default interior | Edited interior | Default rim | Edited rim |
| --- | ---: | ---: | ---: | ---: |
| Light, shifted contours | 5.392 | 5.060 | 8.633 | 8.874 |
| Dark, shifted contours | 5.352 | 5.344 | 7.582 | 7.612 |
| Mean of all six Regular frames | 4.761 | 4.656 | 7.279 | 7.410 |

The profile reduces average interior error, while the defaults give a closer average rim match. On dark tonal steps, the profile also raises Clear rim error from 2.988 to 3.148 on both backends. Check your other materials and window states before applying the preset across an app.

### Take the demos offline

For a playable Liquid Glass example, [build Orbit](../../site/orbit/README.md). The separate music player includes its soundtrack and works without a server. Drag its album sleeve across the landscape, then compare Clear and Frosted on the same track.

To take just the Field Notes editor to a phone, install the pinned site dependencies and build one self-contained HTML file. Run from the repository root and choose a new filename.

```sh
npm --prefix site ci
npm --prefix site run build:offline -- --editor ../field-notes.html
```

Open the file in a browser that runs local JavaScript. A file previewer may block scripts. Try **All sections → Type**, change the title size and switch to **Preview**. The editor keeps the draft and selected photo in memory. Save the text before closing or reloading.

To check a phone without browser developer tools, build the diagnostic edition instead.

```sh
npm --prefix site run build:offline -- --editor-check ../field-notes-check.html
```

Move the slider, rotate the phone, pinch to zoom and switch tabs. Return and tap **Device check**. The snapshot shows the renderer, any fallback reason, canvas and viewport sizes, peak zoom, input types, slider changes and returns from a hidden tab. Tap **Try WebGL 2** to bypass WebGPU for the same scene. Reopen the report to compare the requested preference with the actual renderer. Tap **Use Auto** to restore the default. The draft, slider and current photo stay in place. **Copy report** selects the text for manual copying if clipboard access fails. The report stays local and excludes draft text, photos and file names.

To build all 21 demos, choose a new output directory. The tests also need the pinned Playwright browsers.

```sh
cd site
npm run build
npm run build:offline -- ../touch-demos
npm run test:offline
```

Each HTML file includes its controls, styles, shaders and license. Start with `editor.html` for the responsive editor, `toolbar.html` for grouped commands and mirrored layouts, `interaction.html` for gesture reporting or `table.html` for the music library.

The [offline test](../../site/scripts/test-offline.mjs) runs at a 390 px viewport with the network disabled. Chromium simulates two declined WebGPU requests and checks WebGL 2. Firefox and WebKit exercise the solid fallback. To test only the editor, run `npm run test:offline -- --editor` in `site`. Device policies for local downloads can differ.

### Check motion and touch on a device

Open [Glass in motion](https://glassloom.cloakyard.com/showcase/interaction/) or copy `interaction.html` to the device and open it directly. Follow the [phone and desktop checks](../../docs/integration.md#test-on-a-phone-or-another-computer). The file works offline and keeps the report local. A two-second sweep measures draw intervals only. The sample records the browser backend, including an opaque fallback, and makes no assumption about GPU hardware.

The Web slider honors an app’s synchronous `setValue()` during the last input event, including taps. A page freeze or removal of the slider cancels the drag, even during focus or the final preview. A cancelled preview emits no extra `change`.

With automatic sizing, `mountSurface` watches for pixel ratio changes even when CSS dimensions stay fixed. The backing scale still caps at 3×. Setting `pixelRatio` explicitly leaves that choice with the host.

To repeat the [Orca checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/interaction-access.json), serve the built site on loopback and run `SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --interaction` from `site` on a Linux accessibility test host. The runner creates a fresh Xvfb display and accessibility bus per browser. It checks both switch states and the slider’s spoken name and adjustments as focus moves from Sun to Lens and back.

### Browser support

| Recorded engine | Tested behaviour |
| --- | --- |
| Chromium 161 | WebGPU and WebGL 2 on SwiftShader, opaque mode, shader integrity failure, WebGPU device replacement and recovery from WebGL context loss. |
| Firefox 162.0.1 and WebKit 27.2 | Opaque controls with both GPU APIs disabled. The separate [M2 Max study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/README.md) checks WebKit and Chromium on WebGPU and WebGL 2 and Firefox on the bare WebGPU frame. |

The [consumer test](../../site/scripts/test-web-consumer.mjs) compares two fresh builds byte for byte. In CI, the second build comes from the extracted Web ZIP. It checks every file against `SHA256SUMS`, matches the app against the fresh build and serves the extracted files under a nested path. To repeat this locally, set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` directory before running the test.

On Chromium the test adds a newline to otherwise valid WGSL. Integrity checking rejects the response, the panel stays opaque and ArrowRight still changes 50% to 51%. The three forced opaque runs issue zero shader requests. [Recorded versions and results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json)

For a longer recovery check, run this from the checkout after installing the site dependencies and Playwright Chromium.

```sh
node site/scripts/test-web-consumer.mjs --chromium-only --stress
```

Per renderer, the standard run exercises three artwork revocations and 12 cycles each of rotation, panel collapse or opacity, overlapping app and tab pauses, and page suspension. Browser lifecycle events are simulated. Stress mode runs 100 of each and [checks memory](#measure-recovery-memory). To test the extracted ZIP, run **Glass profiles and browser optics** on `dev` in GitHub Actions with `stress` enabled.

The test compares the first restored frame with a full repaint, checks canvas dimensions and counts live resources. Six idle frames must submit no work.

### Reduce shader startup work

By default, `mountSurface` and React’s `useEditorGlass` wait for an animation frame to paint the first backdrop. If you already have a small, ready backdrop, pass `eager: true` at mount. [Coastline](example/explore.mjs) uses this option to start setup in a microtask, after the current code finishes mounting the controls. You can still suspend the surface or revoke the image in the same turn. On WebGPU and WebGL 2 the first live frame can draw as soon as the pipeline is ready. Pending input, a resize or a replacement backdrop keeps its scheduled frame. Later redraws use animation frames as usual.

An eager paint can read layout and run your painter before the browser next updates the screen. Keep the default when the painter is expensive or the layout is changing. The flag does not wait for the driver or guarantee glass on the first visible frame.

On the eager WebGL path, shader downloads start immediately. Linking waits for a task after the first animation callback to give the browser a chance to display the artwork.

WebGL 2 compiles a single vertex shader per renderer. The glass, backdrop copy and foreground artwork programs share it, even when a control first needs its artwork during a press. Each fragment shader is still linked and checked separately.

Choose the initial shader in `mountSurface` based on the first visible layers.

- Keep the default for grouped or inactive surfaces, ellipses and per-corner radii.
- Use `preferStandalone: true` for active individual panels or lenses, as in Volume and Field Notes. The React editor hook enables it.
- Use `preferStandalone: "controls"` for active controls that need button finishes alongside other materials.
- Use `preferStandalone: "dock"` for a tab bar with circular corners, buttons and a raised tab, as in [Coastline](example/explore.mjs). WebGPU uses the controls shader. WebGL 2 omits standard materials, continuous corners, pull sheets and track or selection bevels.

| Compiler input | Default | `true` | `"controls"` | `"dock"` |
| --- | ---: | ---: | ---: | ---: |
| WebGPU (WGSL) | 71,191 bytes | 43,503 bytes | 55,088 bytes | 55,088 bytes |
| WebGL 2 (GLSL fragment) | 103,651 bytes | 65,903 bytes | 81,584 bytes | 68,255 bytes |

The [consumer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json) and [dock comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/dock/pixels.json) measure source sent to the driver. All variants derive from the same shader. If a later frame needs an unsupported finish or outline, the controls temporarily use their solid fills while the full shader compiles on the same device or WebGL context. This switch needs no extra download. The full path stays active across page restores. A failed switch follows the [normal recovery policy](#renderer-selection-and-recovery).

From the repository root run `node site/scripts/test-web-consumer.mjs --measure-controls` to time the button path, or use `--measure-startup` for active panels. Each backend alternates eight pairs on fresh devices or contexts with the shader sources already loaded. Times include first canvas readback and exclude network delivery and physical presentation. The [software measurements and Apple simulator runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/controls/README.md) show why each target needs timing. The [optics check](../../site/scripts/capture-web-glass.mjs) compares compact and full shaders pixel for pixel within each backend.

### Measure recovery memory

Run the backdrop replay alone in Chromium with SwiftShader. Add `--stress` for 100 cycles per renderer.

```sh
node site/scripts/test-web-consumer.mjs --measure-recovery
```

The replay checks `bufferBytes` and `textureBytes` against the original frame for that orientation on every restore. Both must be zero at `suspended` and `destroyed`. These counts cover requested frame storage, including blur levels. They exclude canvas buffers, driver padding and caches.

`firstFrameMs` gives the sample count, p50, p95 and maximum wait for the first restored canvas readback. Each rotation contributes two samples, portrait and landscape. Panel, tab and page restores contribute one each. Only a page restore rebuilds the renderer.

`slowestFrameMs` breaks down the slowest cycle in each phase. `lateFramesMs` lists every completed readback over five seconds. The command still runs the other renderer before reporting failure.

- On a WebGPU page restore, `throughAdapter` includes scheduling and adapter selection. `device` covers device creation. `pipelines` includes module creation and the wait for all three concurrent pipelines.
- On WebGL 2, `throughLink` runs from page restore through the last successful program link check.
- `throughDraw` covers the remaining time until the surface reports a draw. `canvasCopy` includes sizing and drawing into the test canvas. `pixelRead` covers reading its pixels. Either can wait for GPU work. Measure physical display latency with a device trace.

`jsHeapBytes` includes the test harness. On Linux, `rendererPssBytes` and `gpuProcessPssBytes` report proportional resident memory for the test browser's processes when available. Shared pages count proportionally. These measurements overlap, so keep them separate. Use a device profiler for physical GPU memory.

### Backing resolution

The development version of `mountSurface` caps the requested scale at 3×, then fits both canvases to the renderer’s texture limit and `maxBackdropPixels` (default 16,777,216). Pass a positive integer, for example `maxBackdropPixels: 3840 * 2160`, to limit a large panel to a 4K pixel count. This is a per-surface pixel budget. The renderer also needs space for intermediate textures and artwork.

Keep the CSS size independent of the canvas attributes. Paint from `art.width` and `art.height`, and use the scale passed to each layer’s material function. CSS layout and hit targets keep their original size. The requested scale returns automatically when the panel fits again.

### Renderer selection and recovery

On secure pages, `mountSurface` requests the default WebGPU adapter. If the browser returns null it tries the compatibility feature level once. The host tries [WebGL 2](webgl.mjs) when WebGPU is absent, both requests return null, an adapter refuses a device or the browser cannot create a WebGPU canvas. The fallback must happen before the canvas has a WebGPU context. A rejected adapter request, a shader integrity error or a failed pipeline leaves the controls opaque. The lower-level `createGlassRenderer` uses WebGPU only.

On `dev`, set `webgpu: false` on `mountSurface` to go straight to WebGL 2 on a secure page. Retries keep this choice and `webgpuReason` reads `"webgpu-disabled"`. Set `webgl: false` for WebGPU only. Set both to `false` for solid controls without a GPU request. To change the backend after mounting, destroy the surface and mount a new one with a fresh glass canvas.

In the 0.3 development build each renderer gets **15 seconds** for asynchronous setup. If a WebGPU adapter or device stalls before the canvas is bound, WebGL 2 gets its own attempt. A stalled shader download or pipeline leaves the controls opaque. Set `startupTimeoutMs` on `mountSurface` or `useEditorGlass` to change the deadline in milliseconds. Use `0` to disable it. Changing it through `setLayout` or the hook applies to the next attempt. Timers cannot interrupt synchronous work on the browser's main thread.

As soon as a surface acquires a WebGL 2 context, it requests the renderer module, the generated GLSL module and the original shader source together. The browser shares the GLSL module with the renderer. A custom shader loader can run before either module finishes downloading. Honor its abort signal so a module failure releases pending work. Controls remain usable while the requests finish and Glassloom checks the source.

WebGL 2 submits both shader stages before checking the link. It uses `KHR_parallel_shader_compile` when available. Otherwise it waits for a GPU fence before querying the link status. This gives the browser time to process input, but setup can take longer and the final check may still block.

Each mounted surface gets one automatic recovery, including a loss during setup. WebGPU requests a replacement device. WebGL 2 waits for the browser to restore its context before rebuilding the shaders. On a high-density display, the first WebGL submission is confirmed with a nonblocking GPU fence. A context loss before confirmation caps automatic resolution at one backing pixel per CSS pixel on recovery.

During [iPhone viewport changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/recovery/transient.md), a restored context can report `INVALID_VALUE` (`0x501`) before the first texture allocation. If this happens during setup, Glassloom discards the programs and links them once more within the same startup deadline. Initial loads, draw errors and manual retries skip that extra attempt. It does not reset the recovery limit.

WebGL can also report `OUT_OF_MEMORY` without losing the context. If the first draw used automatic resolution above 1×, Glassloom releases that frame and uses the same recovery allowance to retry at 1× with a full backdrop upload. CSS geometry stays unchanged. An explicit `pixelRatio` takes precedence. Further failures leave controls editable in opaque mode. Check for `webgl-memory` in `onState` when troubleshooting.

On the 1× retry, an overlay first tries to copy each layer from the canvas into its existing snapshot. If the driver rejects that copy, Glassloom keeps the snapshot and replays the frame once into a separate texture before displaying it. On the [820 × 1180 Orbit player](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/chromium/README.md) the direct copy saved 3,870,400 bytes of texture requests. A second memory error stops rendering without trying the larger allocation.

Show **Retry glass** when `onState` reports `canRetry`. Call `surface.retry()` from the button or `retry()` from the React hook. A return value of `true` means the request was accepted. Wait for `backend` to confirm recovery. Neither a retry nor a page restore resets the automatic recovery limit.

Pass `shader: loadShader` to share a verified download across surfaces using the same module. A custom loader receives an `AbortSignal` as its first argument. The packaged loader stops the fetch when the last waiting surface leaves. The verified shader stays available for offline recovery in that document. A fresh page load still needs the package assets.

On `dev`, switching to another browser tab automatically pauses the hidden document. To pause an editor that stays mounted behind another panel, call `surface.setSuspended(true)`. Both paths cancel unfinished setup, shrink the canvases to one pixel and release frame textures and layer buffers. Compiled pipelines stay available. Call `surface.setSuspended(false)` to clear the app pause. Painting resumes when the page is also active and visible.

A browser freeze or `pagehide` also releases the renderer. On return the first frame repaints the current backdrop even if its key is unchanged. A late device from an earlier request is discarded. Pausing retains access to artwork. [Revoke it](#revoke-artwork-before-switching-files) before entering a protected tool.

If a panel collapses during setup, the host releases any pending device. A collapsed panel shrinks both canvases to one pixel. An opaque panel keeps the full backdrop. Both release frame textures and keep any compiled pipelines. Forced colors and reduced transparency take precedence over acquiring a device.

Both renderers use the same material bytes, clipping and layer order. WebGL 2 requires the exact shared shader. The builder checks its SHA-256 against [the generated GLSL](glass-glsl.mjs) and the browser checks the loaded source again before compiling. To change the optics, edit [glass.wgsl](../../shaders/glass.wgsl), install `naga-cli` 31.0.1 and run `python3 scripts/webgl-shader.py` from the repository root. Use `--check` to verify the generated file. Consumers need only the built files.

Read `onState.backend` for the active renderer (`"WebGPU"`, `"WebGL 2"` or `null` while opaque or starting). `webgpuReason` records why the host tried WebGL 2. When the browser loses the WebGL context the host shows the opaque controls until the restore event. The host rebuilds the renderer from the current control values.

### Diagnose an opaque surface

Open the [hosted GPU check](https://glassloom.cloakyard.com/check-gpu/) or the generated `check-gpu.html` on the same device as the demo. The standalone file also works offline. No browser flags are required.

**Graphics ready** means WebGPU passed. **WebGL 2 fallback ready** means WebGL 2 passed after one of the fallback conditions above. Both paths draw Clear and Regular lenses over alternating black and white stripes. The outer stripes must stay sharp and Regular must soften the center more than Clear.

On failure, read the last attempted row. A dash means the step was skipped. A rejected adapter request or a failure after WebGPU takes the canvas does not start WebGL 2. **Copy results** copies the outcome, address scheme and attempted steps without the URL or file path. If clipboard access is blocked, copy the selected text.

The 0.3 check allows 15 seconds for WebGPU, including both pixel reads. A stalled adapter or device request can still lead to **WebGL 2 fallback ready**. Look for **Timed out** on the individual step. Choose **Run again** to clear the old report and retry. The diagnostic checks a small fixture. Confirm the actual renderer in the app too.

Music library, Almanac, Settings and the standalone example display the reason below the renderer status. To show the same message in another app, pass a dedicated, initially hidden element such as `<small id="diagnostic" role="status" hidden></small>` to `mountSurface` as `diagnostic: document.getElementById("diagnostic")`. For a custom or translated message, read `reason` and `detail` in `onState`. A successful draw, a user-selected opaque surface and reduced transparency all have a null failure reason.

| Reason | What to check |
| --- | --- |
| `insecure-context` | Use HTTPS or loopback on the device running the browser. A phone viewing a laptop’s plain HTTP LAN address is outside loopback. |
| `missing-api` | The context is secure but the browser has no `navigator.gpu`. Check browser support and device policies. |
| `no-adapter`, `adapter-request` | The API exists. Chrome can still decline to expose a compatible graphics adapter. Keep driver safety checks enabled. |
| `canvas`, `device-request` | Use a separate output canvas and check device availability. |
| `webgpu-timeout` | WebGPU took too long. Check `webgpuReason` alongside `backend` to see if WebGL 2 took over. |
| `startup-timeout` | Check the shader request and graphics driver. Retry once the connection or device recovers. |
| `shader-load`, `pipeline` | Check the versioned shader response and digest, then the browser’s shader compilation messages. |
| `draw`, `gpu-error`, `device-lost` | Check texture dimensions, the backdrop source and the device error in the console. |
| `webgl-context`, `webgl-pipeline`, `webgl-draw` | Check WebGL 2 availability, shader compilation and texture limits. Use a fresh output canvas for each surface. |
| `webgl-source` | Rebuild the generated GLSL and ship it with its matching WGSL. A custom WGSL shader needs a matching translation. |
| `backdrop-lost` | The source canvas lost its 2D context. Keep the controls usable. Glassloom pauses draws and repaints the artwork on restoration, even if its key is unchanged. |
| `backdrop-error` | A backdrop key or paint callback failed. Glassloom clears the previous frame and shows opaque controls. Call `surface.invalidate()` once the artwork is ready or supply a new source with `surface.setBackdrop(...)`. |
| `webgl-lost` | Continue using the opaque controls while the browser restores the context. |
| `webgl-recovery-limit` | The context is back after a repeated loss. Offer a manual retry when `canRetry` is true. |

On Android, a downloaded HTML page may open under `content://`. Glassloom checks the browser’s actual secure-context flag. A secure page with the WebGPU API can still receive two null adapter responses. That happens before the glass shader runs.

The [standalone checks](../../site/scripts/test-gpu-fallbacks.mjs) exercise an HTTP origin and simulated failures on a phone-sized Chromium viewport. For the [compatibility result](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json), the test withholds the first adapter and passes the compatibility request to Chromium on SwiftShader. With both adapter responses withheld, the slider rendered through WebGL 2 and retained an edit across a simulated context loss. Hardware and mobile browsers still need device runs.

## Lay out a glass control

Try [Glass layout](../../site/src/pages/showcase/layout.astro) at `/showcase/layout/`. Import `@cloakyard/glassloom/layout.css` in the client entry. The [standalone example](example/index.html) uses the same styles as the field guide.

```html
<div class="gl-column">
  <div class="gl-row" style="width:100%">
    <span class="gl-text" data-truncate>Selected: Lake</span>
    <span class="gl-spacer" style="min-inline-size:12px"></span>
    <span>4 places</span>
  </div>
  <span class="gl-divider"></span>
  <a class="gl-link" href="#notes" id="field">Field notes</a>
</div>
```

Rows and columns center their children across the short axis. Set `gap` to override the 8 CSS pixel spacing and `align-items: baseline` to align mixed text sizes in a row. Each spacer shares the remaining space. Give it a minimum inline size in a row or block size in a column. Set `dir="rtl"` to reverse inline flow. A divider stretches across the stack. Use `.gl-layers` to center children in one grid cell, with later children in front. Set `overflow: hidden` on a sized group when clipping should also limit pointer hits.

`.gl-text` wraps by default. Add `data-truncate` to show an ellipsis on one line. Inside a `.gl-label`, give the decorative icon `aria-hidden="true"` and the title `class="gl-text"`. Set `data-style="title"` or `data-style="icon"` on the label to show one part. The icon-only style keeps the title available to assistive technology.

Import [setLinkDestination](link.mjs) from `@cloakyard/glassloom`. Call `setLinkDestination(anchor, null)` to remove the URL, clear focus and expose a disabled link. Pass a trusted destination to restore native navigation and any previous tab index. Web links open with Enter. In the SwiftUI recording with Keyboard Navigation enabled, Space activates the link. The example uses local fragments so navigation and Back work offline.

The optional `.gl-link` class matches [GlassLink’s neutral background colors and focus bounds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/links/README.md). Use `--gl-link-ink`, `--gl-link-pressed` and `--gl-link-disabled` for other backgrounds. Keep an underline for links within prose. For a standalone control, `draggable="false"` lets a pointer leave and re-enter during a press without dragging the URL or selecting the text.

## Fit controls and read geometry

Open [Adaptive layout](../../site/src/pages/showcase/adaptive.astro) at `/showcase/adaptive/`. Give the container a bounded size. Each immediate child wraps one alternative. The first visible alternative that fits wins. If none fits, the last visible one can extend beyond the container. Use `hidden` on a wrapper or its child to exclude it. When all alternatives are hidden, `fit.selected` is `undefined` and the selected index is −1.

```html
<div id="actions" style="width:100%;height:52px">
  <div><button data-fit-focus="save">Save document</button></div>
  <div><button data-fit-focus="save">Save</button></div>
</div>
```

```js
import {mountViewThatFits, mountGeometryReader} from "@cloakyard/glassloom";

const slot = document.querySelector("#actions");
const fit = mountViewThatFits(slot, {axis: "horizontal"});
const reader = mountGeometryReader(slot, (geometry, parent) => {
  const offset = geometry.relativeTo(parent);
  console.log(offset.x, offset.y, geometry.local.width, geometry.scaleFactor);
}, {relativeTo: slot.parentElement});
```

Use `horizontal`, `vertical` or the default `both`. Give the candidates intrinsic or fixed sizes on the tested axes. Keep the wrappers free of margins and padding. The wrappers keep the same DOM nodes mounted. Rejected branches are inert, clipped and invisible. An edit stays on its original control. For equivalent actions in other branches, repeat a `data-fit-focus` key to move focus on resize. Hidden or inert matches are skipped. The first available tab stop is the fallback. Bind shared values in the host if both editors must show the same text. Remount if replacing the set of alternatives.

`readGeometry(node)` returns the current border box in viewport CSS pixels. `local` resets the origin to zero and `relativeTo` subtracts another snapshot’s origin. Read both in the same pass. These are axis-aligned visual bounds. The reader observes element sizes and scroll events, including [nested scrolling in shadow roots](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-layout/README.md). Call `reader.refresh()` after moving an element without resizing or scrolling, for example after a translation. Use `fit.refresh()` to resolve a change immediately and read `fit.selected`. Call both controllers’ `destroy()` methods on removal.

Register each candidate’s glass layers with the shared surface. Pass `onChange: surface.invalidate` to the fit controller. Only the active alternative contributes to the shader. The [comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/adaptive.json) checks eight sizes, 28 accepted clicks and a single physical pixel for the rule in both appearances at 1× and 2×. To repeat the pixel check, run the Web suite. The [grader](../../scripts/verify-adaptive.py) reads the SwiftUI images and hit log directly.

## Group form fields and commands

Use a native fieldset with a legend to give related fields one shared title. A fieldset without a visible legend can use `aria-label`. Put `disabled` on the fieldset to disable all editors in the body.

```html
<fieldset class="gl-box">
  <legend class="gl-box-title">Destination</legend>
  <div class="gl-box-body gl-form">
    <label class="gl-field"><span>City</span><input name="city"></label>
  </div>
</fieldset>
<div class="gl-control-group" data-gl-inline role="group" aria-label="Actions">
  <button type="button">Save</button>
  <button type="button" disabled>Edit</button>
  <button type="button">Send</button>
</div>
```

Use `data-gl-inline` for text commands outside the toolbar. Each button fits its label and the group wraps in narrow spaces. On devices with a coarse pointer the buttons have a minimum target size of 44 × 44 CSS pixels. See the [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/group-box/README.md).

## Group commands in a toolbar

Try [Adaptive toolbar](../../site/src/pages/showcase/toolbar.astro) at `/showcase/toolbar/`. Use a named group of native buttons for each unit that should move together. The same `.gl-control-group` styles work outside a toolbar.

```html
<div id="tools" class="gl-toolbar" role="group" aria-label="Photo commands">
  <strong data-toolbar-title>Places</strong>
  <div class="gl-control-group" role="group" aria-label="Navigation" data-priority="1">
    <button type="button" aria-label="Previous">←</button><button type="button" aria-label="Next">→</button>
  </div>
  <div class="gl-control-group" role="group" aria-label="Create" data-spacer="flexible">
    <button type="button" aria-label="Add">+</button>
  </div>
  <button type="button" data-more aria-label="More" hidden>…</button>
</div>
```

```js
import {mountToolbar} from "@cloakyard/glassloom";

const tools = document.querySelector("#tools");
const toolbar = mountToolbar(tools, {titleWidth: 232, trailing: true, backLabel: "Back"});
```

For a command bar without a title, omit the `data-toolbar-title` element and `titleWidth`. Pick a placement for the spacing you want. Both placements keep 44 px targets on desktop and touch screens. Position the bar within the safe area in your app.

- `topBarTrailing` packs groups at the trailing edge. Put two actions in one group and the next action in another to insert a fixed gap between the two surfaces.
- `bottomBar` shares spare space between flexible gaps. To center the middle of three actions, use three one-button groups and put `data-spacer="flexible"` on the second and third groups.

```js
const playback = mountToolbar(document.querySelector("#playback"), {
  placement: "bottomBar",
  metrics: {flexibleGap: 12},
});
```

The outer insets respond to the bar’s own width, including in a split pane. Set `metrics.leadingInset` and `metrics.trailingInset` to pin either inset. With a title, `metrics.titleGap` separates the title from the first visible command. Insets shrink before the More button loses space. See the [SwiftUI measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/toolbar-spacer/README.md).

Label each icon button with `aria-label` and attach its action to the original button. More uses that button and the group’s name for its submenu. Left and Right change levels, reversed under `dir="rtl"`. Escape returns to the parent or closes the menu. When a highlighted action returns inline during resize, it regains focus.

For actions that belong in **More** at every width, add a group with `data-overflow-only` before the More button. Keep the group hidden in your HTML so its contents stay out of the tab order before mount. Register the click handler on the source button as usual.

```html
<div class="gl-control-group" data-overflow-only hidden role="group" aria-label="Copies">
  <button type="button" id="duplicate">Duplicate trip</button>
</div>
```

One button adds a row directly. Multiple buttons add a submenu named for the group. Custom groups and commands that collapse on resize follow document order. With More focused, Down opens at the first available row and Up opens at the last. To withdraw a custom action, hide its button and call `toolbar.refresh()`. If no commands need More, the trigger disappears. [Compare the phone and tablet behavior](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/toolbar-overflow/README.md).

For a live menu over canvas artwork, use `shapeLayer(target, () => ({role: "menu", strength: 0.5}))` in a surface. At Regular the material diffuses fine detail between commands. Clear, Frosted, continuous corners, inactive windows and increased contrast retain their usual treatment. [Almanac](../../site/src/pages/showcase/almanac.astro) samples the board under its title menu. The dialog owns the glass canvas so it follows the touch reveal. The original buttons keep focus and input. Suspend the surface while closed and keep the solid dialog fill when the panel moves beyond the available artwork. The renderer cannot sample arbitrary HTML behind a dialog.

Menus open at full size with a mouse or keyboard, including Shift+F10 on a row. With touch, the menu expands over its button and opens upward when there’s more room above. Row menus expand from the contact point. Tap to open, or hold and slide to an enabled item. Lift to choose it. Sliding past the rows and lifting clears the preview and keeps the menu open. Tap outside to dismiss. Short lists also support sliding after opening. Longer lists keep native scrolling.

Hold a toolbar or command button to see it brighten and lift. After 200 ms the menu opens from the button’s resting bounds. Sliding can open it sooner. The button eases back to its original size over the first 40 ms of the reveal. Reduce Motion skips the lift and reveal animations. Press an arrow key to reveal the focused command immediately. Closing midway reverses the visible outline. On an elongated button, the far edge trails the near corner on the way back. Press again during that return to reopen from the visible shape. Tree and table menus return to the original contact point if the row is still there.

Only visible commands accept a slide. A native tap that starts while a row is transparent cannot activate it later, even if the browser delays the click. Long menus keep native scrolling. The highlight follows your finger while the labels stay still. Lifting chooses the row under your finger even if the highlight is catching up. Changing the list or disabling a command during a slide cancels the gesture. Set `--gl-menu-press` for the button wash and `--gl-menu-highlight` for the row fill. Reduce Motion skips the lift, reveal, glide and return.

Single taps use the browser’s click. On a menu that fits without scrolling, WebKit can omit the click when you tap the same row twice quickly. If both releases land on that row less than 200 ms apart and no click has arrived, the second release activates the command once. A delayed click cannot steal a keyboard selection or interrupt a new slide. If WebKit delivers a queued second tap to the button uncovered by the first click, the menu stays closed. A new press after the click can reopen the menu immediately.

Dismissal releases the commands and restores focus immediately. The visible outline narrows and widens into the button. A quick slide can reverse the opening while it is still expanding. Tap the same button again to catch the surface mid-return when the button and panel bounds are unchanged. Reduce Motion skips both animations.

Touch command menus use a 15.625rem panel with 32px corners on screens up to 520 CSS pixels wide. Wider screens use 14rem and 24px corners. The menu leaves at least 6px on either side of the viewport. Set `--gl-menu-surface` for the translucent fill and `--gl-menu-blur` for the backdrop blur (default `4px`). Reduced transparency disables backdrop filtering. Increased contrast and forced colours use the system canvas.

To coordinate a custom surface, import `menuTiming` from `@cloakyard/glassloom`. Pass the result of `menuTiming({duration: 320, bounce: 0.16})` as the timing options to `element.animate()`. The returned duration includes settling time (400 ms with these defaults). Check the user’s motion preference before starting a custom animation.

For a persistent popover that can reverse while closing, `menuCurves()` from `@cloakyard/glassloom` returns six CSS `linear()` easing functions. Run them together over `menuTiming().duration`. Use `carry` for the initial movement away from the button, `lead` for the far edge, `widen` for the sides and `unfurl` for the returning edge. The nearest corner uses `tip` and the others use `round`. See [Orbit’s transitions](../../site/orbit/player.css) for the clip geometry, fallback and reduced motion rules.

Use `disabled` or `aria-disabled="true"` to keep an unavailable command visible. To remove it from both the toolbar and More, set `hidden` on the **button** and call `toolbar.refresh()`. Glassloom manages the group’s visibility. Empty groups take no space. An open menu follows changes to text and `aria-label`. Renaming a highlighted command keeps focus on its replacement. Release the key or pointer and activate the new command with a fresh press. The menu rechecks availability and name when you choose a command and again after returning focus.

Groups with a higher `data-priority` stay inline longer. At equal priority, the last group moves first. Put `data-spacer="16"` on a group for a fixed gap before it. Set `trailing: false` to divide spare space among flexible gaps. The optional `metrics` object overrides sizes in CSS pixels. The default diameter is 36 with a 9 px action gap. It grows to 44 when any coarse pointer is available, including on a tablet with a trackpad. Set `metrics.diameter` to keep a fixed size.

Call `toolbar.refresh()` after changing direction, order or group membership. During a pointer drag call `toolbar.refresh({live: true})` immediately after each change of width. The default `liveRestoreMargin` is zero. Programmed resizes use a `restoreMargin` of 12 to avoid repeatedly collapsing and restoring near the threshold. Use `toolbar.destroy()` on removal. The [replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/toolbar.json) checks SwiftUI command visibility, Mac focus routes and mirrored clicks. It applies recorded widths to the DOM and does not time native window resizing.

## Fit the default glass shape

Use `defaultGlassLayer(button, () => ({strength: .5}))` in the surface’s `layers` array. It reads half the shorter side on every draw, requests continuous corners from the same shader as desktop and gives the solid control a CSS capsule. The last default layer to leave a control restores its original four inline corner values and their CSS priorities. While mounted, a capsule only sets the radius when it differs from the required shape. The callback can change bend, strength, saturation and lighting independently. Use `shapeLayer` for explicit radii.

[Glass shapes](../../site/src/pages/showcase/shapes.astro) switches one lens between 128 × 64, 64 × 88 and 76 × 72 CSS pixels. In the [measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/shapes.json), `iou` is silhouette intersection divided by union against the SwiftUI tile. For live glass, `interior` and `rim` are mean absolute RGB differences on a 0–255 scale. The `shift` and circular `control` runs move a blue and cream boundary through six positions. The `change` score measures error in the frame-to-frame response inside the lens. Both runs must return to the original pixels. Opaque mode measures the outline only.

Choose **All nine** for the 520 × 352 board. Move the three boundaries together and watch the stationary bottom row. The `board` scores use the desktop verifier. The compact lens in the middle right should match its isolated crop. Expand **Rim and lighting** to vary `rim`, `highlight` and `halo` independently. At the center position, the `lighting` scores compare 50%, 100% and 150% of each default with SwiftUI. They report the mean rim error across all nine lenses and separately for the compact blue and cream sample. **Reset lighting** restores the three defaults and leaves glass strength and position alone.

## Match CSS and glass corners

Give a `.gl-shape-frame` a width and height. Inside it, use `.gl-shape` and set `data-shape` to `rectangle`, `rounded`, `uneven`, `circle`, `ellipse` or `capsule`. A circle fits the shorter dimension. For an inside stroke, set a CSS border and a transparent background. Set `--gl-radius` for rounded corners. Uneven corners use `--gl-top-leading`, `--gl-top-trailing`, `--gl-bottom-leading` and `--gl-bottom-trailing` and follow text direction.

```js
import {shapeLayer, mountSurface} from "@cloakyard/glassloom";
const panel = document.querySelector(".panel");
const surface = mountSurface({
  art, canvas, shader, paintBackdrop,
  layers: [shapeLayer(panel, () => ({strength: 0.6, continuous: true}))],
});
panel.style.borderRadius = "1.5rem";
surface.invalidate();
```

[shapeLayer](surface.mjs) reads the computed physical radii after layout on every draw. Use a CSS length for each corner or set all corners to `50%` to fill an ellipse. Logical corners follow the element’s writing direction. Set `continuous: true` for continuous rectangular corners. Leave it off for ellipses. Other percentages and two-axis corner lengths trigger the opaque fallback. Call `surface.invalidate()` when changing the radius or direction without resizing.

For a press or page reveal, use a positive uniform CSS scale on the control or its wrapper. Keep corner lengths in local CSS pixels. Glassloom converts them to the displayed size, including nested concentric corners. Rotation, skew and different horizontal and vertical scales are outside this contour match.

For a custom renderer pass `ellipse: true` or `radii: [topLeft, topRight, bottomRight, bottomLeft]` in CSS pixels in place of `radius`. Use these outlines on individual glass lenses. Standard materials, joined groups and control bevels keep their existing outlines. An uneven circular corner may extend past the midpoint if its neighbors leave space. For oversized radii, CSS scales overlapping arcs proportionally. To use SwiftUI’s independent limits, apply `createContainerShape(frame, corners).radiiIn(frame)` to the element’s border radius first.

### Inherit corners from a frame

Use `concentricLayer` on a button or panel inside a Glassloom window. For a custom frame, mark its element with `data-gl-container`. The nearest marked frame or `.gl-window` supplies the shape, even through layout wrappers and shadow slots. Without either marker the layer uses its direct parent.

```html
<section data-gl-container style="display:inline-block;border-radius:38px;padding:8px">
  <button id="share" style="min-height:56px;padding:0 24px">Share</button>
</section>
```

```js
import {concentricLayer, mountSurface} from "@cloakyard/glassloom";
const share = document.querySelector("#share");
const layer = concentricLayer(share, () => ({strength: .5}), {minimum: 12});
const surface = mountSurface({art, canvas, shader, paintBackdrop, layers: [layer]});
```

The layer measures the enclosing border box and the control in viewport coordinates. It subtracts the larger adjacent inset at each corner, follows writing direction and clamps the result to half the child's short side. The optional minimum is a nonnegative CSS length in pixels. It defaults to zero. Parent corners may use CSS lengths or percentages. For an elliptical corner, the shorter axis limits the inherited radius.

Keep the child’s border radius free for the layer. CSS transitions can change the frame’s radius, translate the child or translate a layout wrapper between them. Honor the user’s reduced-motion preference. The layer also updates the solid hit target when the GPU is unavailable. For position changes driven by your own rendering loop, call `surface.invalidateLayout()` on each step.

Moving the same control between frames in a document preserves the layer. Once the control is visible again it follows its new enclosing frame, including a parent in a shadow tree. If you replace the element itself, pass a layer for the new element to `surface.setLayout({layers})`. Removing a layer or destroying the surface releases its observers and restores the original inline corners.

The [automatic corner replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/concentric-web/README.md) covers mirroring, nested frames, moving insets, transition reversal, cancellation and the solid fallback. Browser content uses the frame’s CSS geometry. OS window chrome beyond the page is outside this measurement.

The [Web mask comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/glass-shape-masks/README.md) covers both live renderers on Apple Silicon and software rendering, plus fallback controls in three browser engines. The HTML button owns focus, taps and its accessible name. CSS fallback edges remain circular when the glass uses continuous corners.

The [2× replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/layout.json) checks stack masks, divider contrast, clipped hits, 21 shape clicks, text baselines, link routing and the accessible text of all three labels. Across both appearances and three engines, the lowest SwiftUI silhouette overlap was 99.7% for fills and 95.5% for inside borders. Chromium rounded some painted edges by half a CSS pixel. The two measured lines matched SwiftUI heights, with width differences up to 5.5 CSS pixels. These comparisons use system fonts and browser accessibility snapshots. Spoken labels and hardware WebGPU remain open.

## Keep folders and edits together

Try the [folder browser](../../site/src/pages/showcase/folders.astro) at `/showcase/folders/`. Give the tree an empty container with an accessible label. Import `@cloakyard/glassloom/layout.css` and import `mountTree` and `mountForEach` from `@cloakyard/glassloom`.

```js
const inbox = {id: "inbox", name: "Inbox", badge: 12};
const saved = {id: "saved", name: "Saved"};
const local = {id: "local", name: "Local", children: [inbox, saved]};
const sections = [{id: "library", name: "Library", items: [local]}];
const tree = mountTree(document.querySelector("#folders"), {
  sections, expanded: ["local"], selection: "saved",
  actions(item) {
    return [{label: "Show details", run: () => showDetails(item.id)}];
  },
  onChange({selection}) { showFolder(selection); },
});
filter.addEventListener("input", () => tree.update(sections, {filter: filter.value}));
```

Use unique string IDs across the tree. An update validates the whole hierarchy before changing rows. Each section owns its keyed elements. Filtering shows matching paths and preserves the expansion set for when the filter clears. Closing a branch retains the bound selection and moves the active descendant to a visible ancestor. Removing the selected item selects the first visible row, falling back to the first remaining item if the filter hides everything. `tree.value` returns the selection, expanded IDs and visible IDs. A host update is silent. Call `destroy()` when removing the tree.

When a selection starts Rename, focus the editor directly in `onChange`. The tree finishes its own focus change first. Keyboard navigation keeps the active row visible in a scaled scroll area. [See the focus and scrolling checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tree-handoff/README.md).

Pass `actions(item, {touch})` to offer commands on a hold, right-click or Shift+F10. Each command has a label, a `run` callback and an optional `disabled` flag. The item is the original object supplied by the app. Opening the menu preserves selection. Touch commands are at least 44 CSS pixels tall. Tap one to run it or use the arrow keys and Enter. Escape closes the menu and restores focus. Updating the tree cancels a pending hold and closes the menu.

For editable lists, `mountForEach(container, create, patch)` creates each element once and calls the optional patch function on every update. Use `list.update(items)` to reconcile the order, `list.get(id)` for the existing node and `list.destroy()` to remove the rows. Set draft values in `create` so a later patch does not overwrite an edit. In a `.gl-form`, a `.gl-field` aligns the first text baselines of its label and value. Place a `.gl-field-subtitle` under the title and reference it with `aria-describedby`. Give the title its own ID for `aria-labelledby`. See the [localized form example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/labeled/web/README.md). A `.gl-group` lets multiple fields share a grid with their siblings. Use `--gl-group-inset` for per-child inline margins.

The active row is the tree's single tab stop. Real focus follows the keyboard cursor across filtering and removal. The optional `branchLabel({id, name, count, expanded})` callback supplies a localized accessible name. The folder example includes the number of visible or hidden subfolders so the change is audible even when a reader skips the expansion state. A badge is appended to the name.

## Browse thousands of items

Try [Color collection](../../site/src/pages/showcase/collections.astro) at `/showcase/collections/`. Import `@cloakyard/glassloom/layout.css` and import `mountLazyPicker` from `@cloakyard/glassloom`. Start with an empty, labeled viewport with a bounded height.

```html
<div id="samples" aria-label="Samples" style="height: 320px"></div>
```

```js
const items = Array.from({length: 5000}, (_, i) => ({id: String(i + 1)}));
const viewport = document.querySelector("#samples");
const picker = mountLazyPicker(viewport, {
  items, cellWidth: 96, cellHeight: 44, lanes: "auto", gap: 8,
  create: () => document.createElement("div"),
  patch(node, item) { node.textContent = "Sample " + item.id; },
});
picker.select("2500", "center");
picker.update(items.slice().reverse());
```

Give each item a unique nonempty string ID. Selection follows that ID through a reorder. The listbox keeps focus while the arrow keys, Page Up, Page Down, Home and End move the selection. Style `[aria-selected=true]` to distinguish it. Read `picker.selection` or pass `onChange(id)`. Call `picker.destroy()` when removing the view.

Call `focus()` on the listbox before driving it with the keyboard. Arrow keys and End stay with the focused control, even in a shadow root. A disabled listbox keeps its current option in view. A jump can return `false` if `onRangeChange` replaces its target or starts a newer selection. Read the [virtual picker checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/lazy-picker-handoff/README.md) for examples.

When a coarse pointer is available, including on a tablet with a mouse, the picker raises numeric cell dimensions to at least 44 CSS pixels. Set `touchTarget` to change the minimum or use `touchTarget: 0` to keep exact measurements. A `"fill"` dimension still follows the container. Touch and pen show `[data-gl-pressed]` while held. Scrolling or reordering cancels the press without selecting another item.

For custom cells with interactive children, use `mountLazyCollection` directly. Its return value is also available as `picker.reader` on the picker. `reader.visibleRange` includes the first partially visible item and excludes the index at `end`. `reader.get(id)` returns a mounted node or `undefined`. During [scrolling](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/collection-scroll/README.md), only incoming cells need `patch`. Use `reader.update(items)` to refresh the data for retained cells. Store drafts by ID in your application so they survive scrolling out of view. Use `reader.scrollTo(id, "nearest")` to reveal a cell without selecting it. Other anchors are `"start"`, `"center"` and `"end"`. A hidden viewport remembers the last request until it has space.

When a parent hides the collection, the reader remembers the leading item and the offset within its track. It returns to that item after a resize or reorder. A `scrollTo` request made while hidden takes priority when the viewport returns. Use `reader.update(items, {preserveOffset: true})` to keep the absolute offset through a sort.

When [the lane count changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/lazy-grid/README.md), the focused field or active listbox option stays visible. Geometry changes reposition retained cells without calling `patch` on them. Use `reader.update(items)` for changes to the data.

Use `reader.setCellSize(size, across)` to resize a custom collection in place. The first argument is the length along the scrolling axis. Omit the second to leave the other dimension unchanged. The reader preserves the leading item and the fraction of its track already scrolled. `reader.viewportSize` excludes pinned bars, so Page Up and Page Down move by the number of whole tracks that fit between them.

Set `lanes: 1` and `cellWidth: "fill"` for a vertical stack. For a horizontal stack use `axis: "horizontal"` and `cellHeight: "fill"`. By default the scrolling dimension is fixed in CSS pixels. For [variable row heights or column widths](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stack-reader/README.md), pass `itemSize: (item, index) => item.length` alongside the regular dimensions. Supply a finite positive length in CSS pixels for every item, excluding the gap. The reader evaluates it once per record on mount and each data update. Supply your own estimates while waiting for measurements and call `reader.update(items)` after the sizes change. Multiple lanes require equal sizes.

Use `reader.scrollTo(id, "center", {animated: true})` to animate a jump. A wheel, pointer press, key, data update or a newer jump interrupts the spring. With Reduce Motion enabled the reader jumps directly to the target. During reordering the reader keeps a focused editor in view unless the caller requests `reader.update(items, {preserveOffset: true})`.

For small, fully mounted grids, set `--gl-columns: repeat(3, 1fr)` on `.gl-grid`. Its `.gl-grid-row` children share those tracks through CSS subgrid. Set `--gl-span: 2` on a cell to span two columns and use `--gl-row-gap` and `--gl-column-gap` on the grid to adjust spacing.

### Edit a pane or column size without dragging

Supply a labelled native number field to let people tap or type a size. Keep the field outside the resizable track so that it remains reachable when the track is narrow. The same field shows the size during a drag. Use the optional `gl-pane-size` class for a wrapping label and a larger touch target.

```html
<label class="gl-pane-size">List width (px)
  <input id="list-width" type="number" inputmode="decimal" disabled>
</label>
```

```js
const split = mountSplitPanes(workspace, {
  label: "List width", min: 90, secondMin: 160,
  sizeInput: document.querySelector("#list-width"),
  onResize: width => saveWidth(width)
});
```

Use `sizeInput` on a split, an inspector or a table column. For navigation, use `sidebarSizeInput` and `contentSizeInput`. Give each divider its own input. The binding manages the field's limits, disabled state, step, required flag and value until teardown. It disables fields for unavailable dividers, including hidden columns, the last visible table column and compact inspectors.

Press Enter on a divider to select its current size. Up and Down adjust the native field in single pixels. Type a fractional CSS pixel value and press Enter to apply it, or Escape to discard the uncommitted text. Both keys return focus to the divider. Leaving the field applies a valid edit. Blank, invalid or out-of-range entries cannot overwrite a saved width. Each accepted edit follows the divider's existing commit callback. In navigation the field excludes the one-pixel rule. The stored footprint includes it.

For spoken feedback, keep the label stable and use a separate `aria-live="polite"` region for committed divider changes. Avoid repeating the number while the field itself has focus. See the [inspector example](../../site/src/pages/showcase/scroll-bars.astro) and [reader replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspector-access.json).

### Pin controls and open an inspector

In [Glass at the scroll edge](../../site/src/pages/showcase/scroll-bars.astro), bars sit over the viewport as siblings. Pass the bar elements as `startBar` and `endBar` when creating the collection. It measures them again after a resize so jumps land clear of the controls.

```js
const profile = () => ({safeArea: true, style: "soft", strength: 0.5});
const layers = [
  scrollEdgeLayer(startBar, viewport, {edge: "start", profile}),
  scrollEdgeLayer(endBar, viewport, {edge: "end", profile}),
  shapeLayer(button), // Uses the button's uniform CSS border radius.
];
const surface = mountSurface({art, canvas, layers, scrollSource: viewport,
  paintBackdrop, shader: loadShader});
```

With `safeArea: true`, vertical bars use a stationary fade that reaches up to 36 CSS px past the bar on a device with a coarse pointer and 10 CSS px otherwise. Horizontal bars leave the content visible. Add `presentation: "touch"` or `presentation: "desktop"` to the shared profile to choose the tint and reach explicitly. The [edge comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/safe-area/visibility/README.md) shows the same setting on Metal and Web.

If you supply `backdropKey`, include the scroll offset, selection and any layout changes that affect your drawing. A small scroll can move pixels without changing the visible rows. Glassloom tracks its own edge fades separately. Custom `backdrop` hooks always receive a fresh drawing.

Redraw the visible content in `paintBackdrop` using the art canvas's 2D context. Edge layers run before the glass controls. Set the same `axis` as the collection. Choose `"soft"` for a fade, `"hard"` for glass with a solid fallback, or `"hidden"` to skip the effect. Reduce Transparency suppresses both effects. Set `opaque: true` in the profile to explicitly paint a solid edge. Call `surface.invalidate()` after changing the profile and `surface.destroy()` on teardown.

Use `.gl-inspector-layout` around the main content and a trailing `.gl-inspector` panel. Give the panel an ID and place a named divider and a Done button inside it. Call `mountInspector(layout, {opener, panel, divider, done, min: 164, width: 200, max: 280, contentMin: 160})`. Drag the divider or focus it and press the arrow keys to resize. By default the panel stacks below the content when both minimum widths no longer fit. Pass `replaceOnCompact: main` to let the inspector fill the region instead, where `main` is the main content element alongside the panel. Keep the Done button inside the panel. The hidden content stays mounted, preserving its form controls. Focus moves to `initialFocus` (Done by default) if the focused divider or main control disappears. Escape or Done restores the main content before returning focus to the opener. Widening the layout recovers the preferred width. Call the inspector's `destroy()` on teardown.

On touch screens the divider has a 44 × 44 CSS px center grip. Leave at least 22 CSS px on each side of the rule at that height so adjacent controls stay reachable. The [inspector panel](../../site/src/pages/showcase/scroll-bars.astro) uses `padding-inline` to clear both the grip and overlay scrollbars in either direction. The two minimum widths share the layout’s content box, excluding its border and padding.

A drag preview only changes the visible width. Use `onResize(width)` for persistent updates or for an app-localized live announcement. The [palette](../../site/src/pages/showcase/scroll-bars.astro) announces committed widths and keeps the status outside the collapsing region. If the parent moves or changes size along the resize axis, the shared divider discards that drag even if the release precedes the browser's next resize notification.

Use `onChange` for live layout and `onResize(width)` for committed user edits. Read `inspector.preferred` to keep an unconstrained width. Restore it with `inspector.update(width)`. A valid update within the configured minimum and maximum ends a drag silently, including when it restores the same value. Invalid widths return `false`.

The [collection comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/collections.json) checks clipped tiles, grid spans, clicks and wheel reversal in light and dark appearances at 1× and 2×. The [edge comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/scroll-bars.json) checks 31 states at 1× in each appearance, including right-to-left resizing. SwiftUI had Reduce Transparency enabled, so the native comparison covers row boundaries. The normal fades use the desktop checks. Run the Web suite to repeat both comparisons.

## Choose calendar dates

Try [Almanac](../../site/src/pages/showcase/almanac.astro) at `/showcase/almanac/`. Load the package’s `layout.css` and import the two mount functions from `@cloakyard/glassloom`. Give each calendar an empty host.

```js
const days = {min: "2024-01-24", max: "2024-03-15", today: "2024-02-12",
  excluded: ["2024-02-14", "2024-02-28"], firstWeekday: 1};
const arrival = mountDatePicker(document.querySelector("#arrival"), {
  ...days, label: "Arrival", value: "2024-01-31",
  onChange(date) { console.log(date); }
});
const sessions = mountMultiDatePicker(document.querySelector("#sessions"), {
  ...days, label: "Sessions", anchor: "2024-02-06", value: ["2024-02-06", "2024-02-21"],
  onChange(dates) { console.log(dates); }
});
```

Supply Gregorian days as `YYYY-MM-DD` in years 1 through 9999. The host decides which day counts as today. The inclusive range and excluded days govern navigation. When narrowing a range, pass the values to keep in the same `update` call. An empty range disables the calendar. For multiple selection, supply an array or Set. Reading `value` returns a sorted copy, including offscreen dates.

Tab visits one day per month grid. Arrows move by day or week. Home and End find the first and last available days of the month. Page Up and Page Down remember the preferred day across short months. Hold Shift to move by year. Return or Space commits. Read `cursor` for the focused day or call `reveal(date)` to focus an available day without selecting it. Pass `update(patch, {resetPage: true})` to return to the selection or multi-date anchor even if its value is unchanged. Call `destroy()` on unmount.

On a touchscreen, tap anywhere in the day cell. Swipe horizontally to page through available months without committing a date. Swipes mirror in right-to-left layouts. If the gesture turns vertical, the calendar cancels paging even if the finger turns back. Vertical scrolling and pinch zoom stay with the browser. Pass `swipe: false` to leave horizontal gestures to an enclosing view. Disabled calendars also let the enclosing view scroll.

An [interrupted press](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/calendar-handoff/README.md) cannot commit a stale day or month. A second contact, capture loss, keyboard navigation, a focus change, `reveal()` or a calendar update cancels the pending gesture. The user can start a fresh swipe immediately.

Let the host grow vertically. The month can wrap and the large layout can move it above the navigation buttons. At a 16 px browser root, the English calendar has these starting sizes in CSS pixels.

| `size` | Preferred size | When to use it |
| --- | --- | --- |
| `"large"` (default) | 308 × 328 | General use with a mouse or trackpad. |
| `"large"` with any coarse pointer | 336 × 366 | Touch and hybrid devices. Leave at least 308 px of usable host width for seven 44 px targets. The calendar reduces its side padding first. |
| `"desktop"` | 138 × 148 | Compact pointer layouts. Pass `today` to show a jump to that date. |

Set `locale` for date formatting, `labels` for translated `previous`, `next` and `today` actions, `firstWeekday` from 0 (Sunday) to 6 and `dir: "rtl"` to mirror columns and horizontal keys. Day markers show localized numbers. Each button keeps the full Gregorian date as its accessible name. English weekdays use two letters. Other locales can switch to narrow weekday names. On iPhone and iPad WebKit, day and weekday text scales from Body with a width limit for the seven columns. [Reproduce the calendar checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/calendar/README.md) across 20 locales and browser root sizes up to 200%.

Pass `layers: [arrival.layer(profile), sessions.layer(profile)]` to `mountSurface` with a shared function such as `const profile = () => ({strength: 0.6})`. Each calendar draws one lens behind its buttons and keeps a solid face when the renderer is unavailable. Invalidate the surface after changing the profile.

`mountToolbarTitleMenu(button, {label, items, value, onChange})` takes a list of unique `{id, label, disabled?}` entries and an enabled ID. Type to find an entry or navigate with arrows. Escape cancels. Call `update(id)` to restore a title silently. Updating or destroying the menu during focus return cancels the pending choice.

`mountHelpLink({opener, dialog, label, done})` uses a named button and a caller-owned dialog containing the dismissal button. Both controls support the popover's optional `boundary` and return focus to the opener. Allow space above and below it so the panel can flip near a viewport edge.

For a guide, pass a real anchor with an `href` to `mountHelpLink({opener: anchor, label, invalidate})`. Leave `target` and `rel` on the anchor so the browser handles new tabs, keyboard navigation and modified clicks. Call `setLinkDestination(anchor, null)` to disable it during a content change, then pass the new URL to restore it. The link and the local button share press feedback. See the [working example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-web/README.md).

The [browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/almanac.json) follows the 60 [desktop actions](../almanac.steps) and compares six selected day centres with recorded SwiftUI frames. This covers graphical Gregorian selection. Time fields, wheels, other calendar systems and system Help routing remain open.

The [Orca replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/almanac-access.json) checks focus, date names and pressed states on Linux. Firefox and WebKitGTK matched all 16 speech intervals. In Chromium, Orca skipped February 29 after a month change and the second Next month button. AT-SPI exposed the correct focused controls. WebKitGTK announced the two dialog openers as combo boxes.

## Edit a table

Try the [music library](../../site/src/pages/showcase/table.astro) at `/showcase/table/`. Give the empty host a height and set `overflow-x: auto` if it can be narrower than the visible column minimums plus 37 CSS pixels. Load the package’s `layout.css` and import `mountTable` and `moveTableRows` from `@cloakyard/glassloom`. The optional form gives touch and keyboard users a direct move command.

```html
<div id="music" style="height: 320px; overflow-x: auto"></div>
<form id="move" class="gl-pane-size">
  <label>Starting position <input name="position" type="number" inputmode="numeric" disabled></label>
  <button type="submit" disabled>Move</button>
</form>
```

```js
let items = [
  {id: "albums", label: "Albums", children: [
    {id: "blue", label: "Blue Hour", tracks: 11},
    {id: "echo", label: "Echo", tracks: 7},
  ]},
  {id: "dawn", label: "Dawn", tracks: 8},
  {id: "wind", label: "Wind", tracks: 5},
];
const table = mountTable(document.querySelector("#music"), {
  label: "Releases", items, expanded: ["albums"], multiple: true, reorderableColumns: true,
  branchLabel: ({name, expanded}) => name + (expanded ? ", expanded" : ", collapsed"),
  columns: [
    {id: "label", label: "Title", width: 200, min: 100},
    {id: "tracks", label: "Tracks", width: 100, min: 80, trailing: true},
  ],
  moveForm: document.querySelector("#move"),
  onMoveRows(request) {
    items = moveTableRows(items, request);
    table.update(items);
  },
});
```

Use permanent nonempty string IDs, unique across the whole tree. Give each row a readable `label` or supply it through the first column. Columns read the property named by their ID unless you pass `value(item)`. Click a header to sort siblings, or call `table.update(items, {sort: {id: "tracks", descending: true}})`. Missing values stay last. Pass `{sort: null}` to restore the source order. Set `sortable: false` to omit a sort action. Use `min` and `max` to constrain pointer and keyboard resizing. `table.toggleColumn("tracks")` redistributes the width and keeps at least one column visible.

Give each column a `resizeLabel` string and a `widthText(pixels)` formatter to localize its divider. The numeric width and limits remain available to assistive technology. The divider follows the column when you reorder the headings.

```js
const digits = new Intl.NumberFormat("ar");
const title = {
  id: "label", label: "اسم الألبوم", resizeLabel: "تغيير عرض اسم الألبوم",
  widthText: pixels => digits.format(pixels) + " بكسل",
};
```

`table.ids` returns every expanded ID in display order. `table.value` reports selection, cursor, expanded IDs, sort and fitted columns. Use `onChange(state)` for user changes. Shift extends a range and Control or Command toggles a row in multiple selection mode. A collapsed child remains selected. The grid exposes the nearest visible parent as its active descendant until you expand the branch or move the cursor. Replacing the data drops deleted IDs.

`create(item)` builds a custom cell element and `patch(element, item)` updates it. A mounted cell keeps its element across moves. [Scrolling](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/selection/table.md) runs `patch` only for rows entering the viewport, preserving unfinished edits in rows that remain visible. Call `table.update(items)` after a data or label change, even if the same objects remain in the array. Sorting, disclosure and column changes can also run `patch` again. Keep drafts in the app if they must survive these updates or scrolling out of view.

When the app [scrolls the rows during a drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/table-scroll/README.md), the insertion line follows the gap nearest the pointer. You can continue dragging at the viewport edge after the original row leaves the screen. Escape restores the starting scroll position without sending a move request.

Use `aria-disabled="true"` on the table or its container while the host locks row order. Disabling the table during release cancels the operation even if the host re-enables it in the same event. This also closes an open row menu and retires its commands. After unlocking, start a new drag or issue a new keyboard or form command. See the [interrupted reorder checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/selection/reorder.md).

If focus returns to a cell editor, the table shifts or the page freezes while the grid takes focus, the press leaves selection unchanged. Losing pointer capture also cancels the press. If `onChange` moves focus away or calls `table.update(items)` after selection, the pending drag ends. A late release sends no move request, even if the row IDs match.

Enable `reorderableColumns` to drag headings with a mouse, pen or finger. A tap still sorts. Tab to a heading, or press F6 from the grid if the browser delivers it. Left and Right follow the display direction. Hold Alt with either arrow, Home or End to move the focused column. Escape returns to the rows or cancels a drag. A held drag ends if the header moves, the reading direction changes, focus leaves the heading or the keyboard takes over. The heading and divider are separate targets.

For a custom command, call `table.moveColumn("tracks", 1)`. The final position counts visible columns from one. A hidden column keeps its slot. Invalid or unchanged moves return `false` without calling `onChange`. Save `table.value.columnOrder` for all keys, including hidden ones. Pass the saved array as `columnOrder` when mounting or call `table.restoreColumnOrder(keys)` later. Removed and repeated keys are ignored. New keys follow in declaration order. Pass an empty array to restore declaration order. `table.value.columns` still reports only visible columns and their fitted widths.

The default `density: "auto"` chooses comfortable spacing when any pointer is coarse, including on a hybrid laptop. Otherwise it chooses compact spacing. Call `table.setDensity("comfortable")`, `table.setDensity("compact")` or `table.setDensity("auto")` to change this in place. Comfortable rows and headers are at least 44 CSS px tall. Compact rows start at 24 px and headers at 28 px.

The table uses the header height to size all rows as text grows. Keyboard paging and drop positions follow the new row height. A focused editor takes priority over preserving the leading row and its partial scroll offset. If the grid itself has focus, it keeps the visible cursor in view. A change in row height cancels active drags and closes the row menu.

Built-in headings and cell labels use one line with an ellipsis. Set column minimums for essential labels and size custom editors to fit the row. On iPhone and iPad WebKit, comfortable rows use Body. Compact rows and all column headings use Footnote. [Reproduce the 10,000-row checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/table/README.md) for browser root sizes up to 300%, including edits during resizing.

Touch a row and lift to select it. With row actions enabled, a half-second hold opens the menu without changing selection. A native context menu request can open it sooner. Touch actions have a minimum height of 44 CSS pixels. Moving off the row, scrolling, a second contact, capture loss or a data update cancels a pending tap. Hiding the page or detaching the row also cancels it, even if the same row returns before release. Ordinary touch movement remains available to the browser for panning and zooming. In comfortable spacing, a manual table with `onMove` shows a 44-pixel grip on rows with siblings when the last visible column is at least 84 pixels wide. Only this grip claims a touch drag. Moving an expanded folder keeps its children in order and preserves the selection. Lifting outside the grid, a second contact or Escape cancels the move and restores the original scroll position.

The Music Library lets you hold a row to add it to your selection, remove it or select a range. With `multiple: true`, use `table.select(id, {toggle: true})` to toggle a row and set the anchor. Use `table.select(id, {extend: true})` to select the range from that anchor in the displayed order. Combine both options to add the range to the current selection. A plain `table.select(id)` selects one row. These calls send `onChange` and return true. An unknown ID, a row inside a collapsed branch or a destroyed table returns false without changing the selection.

#### Move rows in manual order

Select rows in one folder. Drag a selected row with the mouse, or use the grip with a pen or finger. The table keeps the source order even when you picked the rows in reverse. Each folder brings its entire subtree. Hold near an edge to scroll. Escape, keyboard navigation, a viewport shift detected on release or a resize cancels the drag and restores the scroll offset. The same rollback applies to the scroll thumb.

- **Enter a position.** Pass a dedicated form with a labelled number input named `position` and a submit button as shown above. Press Enter on the grid or tap the field. Type the first position the selection should occupy and submit to move. Positions start at 1 within the parent. Three rows in a list of 13 can start anywhere from 1 to 11. Escape discards the draft. Leaving the field alone never submits it.
- **Move one step.** Alt + Up or Down shifts a contiguous selection. Supply `actions(item, {touch})` returning `{label, disabled, run}` entries for a context menu. For a single row, use `table.adjacentMove(id, direction)` to check availability and `table.moveBy(id, direction)` to request a move, with −1 for up or 1 for down.
- **Build custom controls.** Read `table.selectionPosition()` or `table.rowPosition(id)` for `{current, count, parent}`. The maximum starting position is `count`. A scattered selection has `current: null` until you group the rows by entering a position or dragging them. A sorted view, a hidden row, mixed parents or a selection of every sibling has no available range. Use `table.moveSelectionTo(position)` or `table.moveTo(id, position)`. These return true when a request was sent. Sending a request cancels a pending row drag, even when the app delays or declines the move.

With `multiple: true`, `onMoveRows` enables group moves. It receives one `{rows, parent, before}` request with stable IDs in source order. A null parent means the root and a null anchor means the end. If you also supply `onMove`, it receives single moves as `{row, parent, before}` just as before. Apps that only need single moves can keep using `onMove` with `moveTableRow(items, request)`.

Publish the new order with `table.update(items)` in the callback, or ignore the request to reject it. The helpers copy only the affected path and leave the original tree unchanged for a no-op, duplicate IDs in a request, missing IDs or a cross-folder move. Call `table.destroy()` when replacing the view to release the form and restore its original values.

The [replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/table.json) uses the desktop step files and [table verifier](../../scripts/verify-table.py). It compares cell markers, selection, header dividers and scroll thumb bounds with SwiftUI, checks nine move callbacks, and compares the body immediately after five drops with a later frame. The [package test](../../site/scripts/test-table-consumer.mjs) checks a 10,000-row jump, editor focus, duplicate IDs, deletion, divider rollback and stable sorting. It also moves an expanded folder alongside a sibling, checks a rejected position and interrupts the custom scroll thumb. The visual comparisons cover single-row moves at two integer scales with a solid grid under a separate glass toolbar. Physical touch drags, column reordering, fractional scale and hardware WebGPU still need comparison.

The grid keeps DOM focus while its active row changes. Each disclosure button exposes its expanded state. As in the folder browser, `branchLabel({id, name, expanded, count})` lets the host include a localized state or child count in the row name. The [Orca replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/table-access.json) compares generated speech with the selected row through disclosure, a jump to the last row and a return to the first. Chromium and Firefox also check the selected AT-SPI row at both ends. Orca can miss a name after a jump. In WebKitGTK it can defer the state until returning to the folder. The replay checks the native row and disclosure control before moving away.

After moving Albums from first to last, press Enter on the grid to hear the position again. Orca read 1 before the move and 13 afterward in all three Linux browsers. Chromium also spoke “Albums moved to 13 of 13” on submission. Firefox and WebKitGTK read the row name on return to the grid. Chromium and Firefox exposed the range through AT-SPI. WebKitGTK exposed a focused text entry, so the test checks that text and verifies the limits separately in the page.

## Resize two panes

Try [Split workspace](../../site/src/pages/showcase/splits.astro) at `/showcase/splits/`. Import `mountSplitPanes` from `@cloakyard/glassloom` and load `@cloakyard/glassloom/layout.css`. Give a bounded container two children. The controller inserts a named, focusable separator between them. Nest another split in either child to build a workspace with more than two panes.

```html
<div id="workspace" style="height: 420px">
  <nav>Library</nav>
  <div id="detail"><div>Preview</div><div>Notes</div></div>
</div>
```

```js
const list = mountSplitPanes(document.querySelector("#workspace"), {
  label: "Library width", min: 100, secondMin: 180, initial: 170,
});
const preview = mountSplitPanes(document.querySelector("#detail"), {
  axis: "vertical", label: "Preview height", min: 100, secondMin: 60,
});
```

Sizes are in CSS pixels and exclude the one-pixel rule. Arrow keys move it by `step` (8 by default). Left and Right follow the physical direction in a mirrored layout. Home and End select the limits. Escape cancels a drag. A parent smaller than both minima plus the divider clips the trailing pane.

After a resize, a press or arrow key uses the new content area, excluding the container’s border and padding. Redirecting focus on press leaves the pane size unchanged. Moving or resizing the container on either axis or switching its reading direction cancels a drag, even in a nested split.

`list.value` follows the displayed width during a drag. `list.preferred` keeps the last accepted size through previews and temporary constraints. Store `null` to preserve equal shares as the window changes. Pass `onResize(size)` to save committed edits in the host. Restore with `list.update(size)` or return to equal shares with `list.update(null)`. Both are silent. Call `destroy()` on each split at teardown. Use `mountSplitView` for navigation with a collapsible sidebar.

On touchscreens the split rule keeps its one-pixel width with a 44 × 44 CSS pixel grip in the middle. Drag across the rule to resize. A swipe along the rule leaves the page free to scroll. The split view, inspector and column headers share [divider handling](panes.mjs). A second finger, lost capture, window blur, a page freeze or a resize cancels the preview without calling `onResize`. On the development branch, an arrow along the resize axis takes over a mouse, touch or pen drag from the saved size. Home and End go straight to the limits. Releasing the pointer cannot commit another resize. An app update also ends the gesture and takes precedence over any late release. See the [touch checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/touch.json).

The [replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/splits.json) uses the same pointer steps and pixel grader as SwiftUI. It checks two scales in both appearances. The last two absolute changes use browser form fields. They do not measure an assistive API setting a value.

Give each separator a descriptive label. The notebook writes the committed size to a polite status region in `onResize`, so a drag produces one update on release. In the [Orca replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/splits-access.json), Chromium and Firefox announced all four size changes. WebKitGTK exposed the updated value and both limits over AT-SPI. Orca repeated the orientation without the size.

## Group tabs and arrange panes

Try [Atlas](../../site/src/pages/showcase/atlas.astro) at `/showcase/atlas/`. Give each direct section a unique `data-gl-section` key, `role="tablist"` and an accessible name. Its direct buttons use `role="tab"`, unique IDs and `aria-controls` pointing to distinct tab panels. The optional direct child with `data-gl-accessory` stays mounted when the layout changes.

```js
const tabs = mountTabDock(dock, {selection: "route", onChange: saveTab});
tabs.update({order: ["route", "notes"], hiddenSections: ["Forecast"], minimized: true});
const layout = mountArrangement(chart, {
  primary: {width: 300, height: 158}, secondary: {width: 160, height: 92},
  gap: 12, fraction: .32, onChange: surface.invalidate,
});
```

The dock keeps `tabs.selection` when a section is hidden. If hiding every section would strand focus on a tab or its panel, the dock moves focus to the accessory when present. `tabs.value` gives the visible tab. An explicit choice replaces the remembered key. Ordering applies within each section. Unknown IDs are ignored and unlisted tabs keep their relative order. Use `order: []` to restore the original order. Arrow keys wrap across sections. The host controls minimization. Set `--gl-tab-height`, `--gl-tab-gap`, `--gl-header-height` and `--gl-accessory-height` on the dock to adjust spacing.

If a compact layout hides the selected tab with `display: none` or `visibility: hidden`, Tab and Shift+Tab enter the group at the first visible enabled tab. The open panel and the host’s selection stay in place. Keyboard entry returns to the selected tab when it reappears. Glassloom rechecks visibility on traversal, including when a media query leaves the tab’s size unchanged. Use `hiddenSections` to change the visible panel too.

### Update badges without moving focus

Use `setBadge(id, value)` on a [tree](#keep-folders-and-edits-together), tab list or tab dock. A number of zero, an empty string or `null` clears the badge. Pass the string `"0"` to display a literal zero. The call returns `false` when the value is unchanged, the ID is missing or the controller has been destroyed. It does not select a destination or invoke `onChange`.

Mount a polite status element outside the controls before updates arrive. Pass the localized announcement only when the change needs to be spoken. A duplicate update leaves the status alone.

```html
<div id="updates" role="status" aria-atomic="true"></div>
```

```js
const status = document.getElementById("updates");
tabs.setBadge("route", 7, {status, message: "Seven routes need review"});
tabs.setBadge("notes", "New");
tabs.setBadge("notes", null);
```

Include `layout.css`. Tab badges use the button's trailing side and preserve its accessible name and existing descriptions. Tree rows keep the count in the row name. A tree badge update survives collapsing and reopening its parent. The next `tree.update(sections)` uses the badges from your new data, so also keep the count in application state.

### Arrange two panes

For a bounded pair of children, `layout.frames` reports the two local rectangles and placement. When both splits fit, the longer axis wins. If neither fits, the secondary pane overlays the trailing or bottom edge. Set `dir="rtl"` to mirror the horizontal placement. Use `layout.update({overlay: true})` to force an overlay. Pin the split with `axis: "horizontal"` or `axis: "vertical"` to keep that direction even when an overlay is necessary. Use `axis: "auto"` to restore automatic placement.

To present only the primary pane, call `layout.update({compact: true})`. The companion stays mounted with its edits intact and leaves the focus order. If focus was inside it, focus moves to the primary pane. Call `layout.update({compact: false})` to bring it back. The layout reports `placement: "primary"` and a zero companion rectangle while compact. `onChange` reports initial geometry and subsequent changes to the rectangles or placement. Repeating an unchanged update does no style writes.

Call `arrangementFrames({width, height}, options)` to query the layout before mounting. Destroy the dock and each arrangement when removing the view.

The [Atlas comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/atlas.json) uses desktop Glassloom recordings for tab positions, chart boundaries and the four placements. The [Orca run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/atlas-access.json) checks generated speech for grouped navigation and the accessory in a separate session per browser.

## Confirm changes and show progress

The [controls module](controls.mjs) exports three helpers.

- `mountConfirmation({opener, dialog, cancel, confirm, fallbackFocus, onClose})` opens a native modal dialog. Use `type="button"` for the launcher and actions. Cancel receives initial focus when available. Otherwise the question takes focus and Tab reaches the first available action. Escape cancels. Set `defaultReturn: true` only for a safe, clearly documented default. With this option, Return can activate a visible, enabled Confirm even when Cancel has focus.
- `mountSecureField(input)` keeps a native password editor and prevents copy, cut and dragging out. The helper never reads the value. The host is responsible for secure transport, storage and autocomplete settings. Both mount helpers return a `destroy()` method.
- `setIndicator(control, value)` updates a native progress or meter element. Wrap it in a `.gl-ring` to draw its normalized value as a ring. Keep an accessible name on the native control.

On [confirmation dismissal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/confirmation-handoff/README.md), focus returns to the opener unless the app directs it elsewhere. If the opener can disappear or become disabled, pass a visible, enabled field or button as `fallbackFocus`. The `onClose` callback receives `true` for confirmation and `false` for cancellation.

The [folder replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/folders.json) checks 20 sidebar states, 12 narrow scrolling states, 15 form hits, 18 sheet states, 11 masked editing states and 12 levels of four indicators. The form markers matched SwiftUI bounds at 2× in both appearances. The browser checks measure selection ranges and control values. Screen reader speech, system clipboard contents, password managers and touch hardware remain unverified.

## Draw artwork behind glass

Try [Images and gradients](../../site/src/pages/showcase/drawing.astro) at `/showcase/drawing/`. The [drawing helpers](drawing.mjs) work on an app-owned canvas in `paintBackdrop`.

```js
const tint = tintBitmap(image, "#8946bd80");
const rasterize = createGradient([[0, 0x2454ed], [.36, 0x17beb7, .85], [1, 0xff6040]]);
const pixels = rasterize(160, 112, 2, {type: "radial", center: [.5, .5], outer: 76});
ctx.putImageData(pixels, 0, 0);
drawBitmap(ctx, tint, {x: 0, y: 0, width: 320, height: 224}, {mode: "fill", anchor: [.5, .5]});
```

The source scale in `original` mode is independent of the canvas scale. Other modes are `fit`, `fill` and `stretch`. The two anchor fractions allocate horizontal and vertical free space or overflow. Clipping defaults to on. Tinting retains the source alpha mask.

Each gradient stop supplies a position, an sRGB integer and optional opacity. Reuse the ramp across sizes and shapes. Linear gradients use normalized `from` and `to` points. Radial gradients take a normalized center and logical `inner` and `outer` radii. Angular gradients use clockwise `start` and `sweep` degrees in unit coordinates. Rasterization returns straight-alpha ImageData. Composite it on an opaque backdrop before handing the result to the shader.

The [drawing replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/drawing.json) checks the desktop coastal bitmap and gradient fixtures. Across three engines, crop edges were within 0.5 CSS pixels and the worst image tile mean absolute channel error was 0.888 on a 0–255 scale. Chromium used SwiftShader for the lens. Firefox and WebKit used an opaque substitute, so their face and rim errors measure the visible fallback difference. Wide gamut and hardware rendering remain open.

## Tune a standard material

Try [Background materials](../../site/src/pages/showcase/materials.astro) at `/showcase/materials/`. Place a `.gl-material` element with a uniform corner radius over the canvas and use `.gl-material-secondary` for secondary ink. Import `materialLayer`, `shapeLayer`, `loadShader` and `mountSurface` from `@cloakyard/glassloom`.

```js
const light = {blurScale: 1.1, tintScale: .95};
const night = {brightness: 8, saturation: 1.2};
const surface = mountSurface({
  art, canvas, shader: loadShader, paintBackdrop,
  layers: [
    materialLayer(panel, "regular", dark => dark ? night : light),
    shapeLayer(button, () => ({strength: .55, continuous: true})),
  ],
});
light.blurScale = 1.25;
surface.invalidate();
```

The exported `thicknesses` are `ultraThin`, `thin`, `regular`, `thick` and `ultraThick`. The shader samples the layers in order. A button can refract the material below it. Its strength is independent of the material profile. Set `blurScale`, `tintScale` and `saturation` from 0 to 2 and `brightness` from −64 to 64. The defaults are 1, 1, 1.3 and 0. For direct draws, pass `standard: {thickness: "thin", blurScale: 1.5}` with the rectangle and radius.

For small text, use the layer’s `protectText` flag. It defaults to `false`. Set it before mounting to protect the first solid frame. When changing it later, call `surface.invalidate()`. This also updates the solid caption colors while drawing is suspended or the backdrop is unavailable.

```js
const layer = materialLayer(panel, "ultraThin");
layer.protectText = true;
const surface = mountSurface({art, canvas, shader, paintBackdrop, layers: [layer]});
```

Protection targets 4.5∶1 for the two supplied ink roles inside the material. It can lighten or darken the live face and adjusts secondary ink on light solid fallbacks. Keep labels clear of partially covered corners. For direct GPU draws, pass `standard: {thickness: "ultraThin", protectText: true}` and provide your own matching text and fallback. The profile callback controls optical tuning only.

Reduce Transparency, forced colors and GPU loss select the opaque treatment. Increased contrast selects a separate solid palette with five distinct tones and two levels of ink. It takes precedence over Reduce Transparency. The preference applies to standard materials independently of Liquid Glass strength. The [reference chart](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-contrast/) compares live patches, stripe blur and increased contrast with SwiftUI on macOS 27.3.1. The [reduced-transparency reference](https://github.com/cloakyard/glassloom/tree/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/material/swiftui/) covers the other solid palette. These checks use controlled backgrounds and browser preference emulation. Live vibrancy can still differ on real artwork.

If you stop drawing inside a media change listener, `materialLayer` updates the visible solid face and both ink colors before `surface.setSuspended(true)` or `surface.setBackdrop(null)` returns. The [interrupted paint replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-preferences/handoff/README.md) checks automatic appearance, explicit app overrides and focus through suspension, artwork revocation and backdrop context loss.

## Anchor a panel and edit a color

Open the [tint studio](../../site/src/pages/showcase/palette.astro) at `/showcase/palette/`. Use `mountPopover({opener, dialog, initial, boundary, edge, fallbackFocus, onClose})` with a button and a labeled native dialog. The optional boundary limits placement inside the viewport. The default edge is `bottom`. Anchored panels try the opposite side and then the other axis if space runs out.

Use `top`, `leading`, `trailing` or `center` for other placements. A centered dialog follows the visible viewport and any keyboard bounds the browser reports. If `edge` is a callback, call `reposition()` when its result changes. Use `open({returnFocus: field})` for a shortcut that should return to a specific element. Plain `open()` returns to the opener. Supply `fallbackFocus` if the opener can disappear, become disabled or move inside an inert container. A [focus change made by your app](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/modal-handoff/README.md) during dismissal takes precedence. Call `dismiss()` to close. The optional `onClose` receives the reason.

A 13 px arrow joins the panel to the button. It follows the button, scroll and boundary changes without polling on each frame. Centered panels, menus and narrow or clipped edges with no safe attachment omit the arrow. Use `arrow: false` for a detached panel, including hosts that block embedded SVG images. Set `--gl-panel` on the dialog to give the panel and arrow one opaque color.

A touch reveals the attached panel from its arrow using the same spring as the other presentations. Pass `spring` with the [menu timing options](menu-motion.mjs) to tune it. Mouse, keyboard and Reduce Motion open immediately. Turning on Reduce Motion during the reveal finishes the transition. An outside tap dismisses and consumes the tap. A pan across the backdrop leaves the panel open.

Use `adaptive: true` for a searchable panel that should stay open when zoom or a keyboard covers its opener. The panel can move into a wider space beside a floating keyboard when the browser reports its bounds. Adaptive panels omit the arrow by default. Pass `arrow: true` to show it when there is room. Removing the opener still dismisses the panel. The editor sidebar enables adaptive placement automatically.

```js
const picker = mountColorPicker({
  opener: editButton, label: "Tint", edge: "top", value: [34, 126, 146, 255],
  onChange: bytes => preview(bytes),
  onCommit: bytes => save(bytes),
});
```

Each array holds red, green, blue and opacity as integer bytes from 0 to 255. `picker.value` returns a copy of the saved color. The picker uses the shared media sliders and glass buttons. Each range exposes its channel name and byte value and supports the browser’s arrow keys, Home and End. On touch the hit regions are at least 44 px high. Inside a narrow panel the name and number move above the rail.

Pass `supportsOpacity: false` for RGB only, or supply a function to choose the mode each time the picker opens. RGB mode hides Opacity and previews an opaque color. Only Done saves it. When a focus handler opens the same picker again, the previous edit finishes before the next draft begins.

Escape, Cancel, an outside click or loss of the opener rolls back a live preview. The outside click is consumed. `picker.setValue(bytes)` replaces the saved color and closes an open dialog. It ends any slider preview silently, so an old color cannot reach `onChange` or `onCommit` during focus return. Use `destroy()` on either controller when removing the view.

The [40-state replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/palette.json) measures content rectangles, focus, sliders, commit counts and pixels over black and white. The [color picker replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/color-picker/web/README.md) tests focus handoff, touch interruption, host replacement and channel values. The [attachment replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/popover-attachment/README.md) compares all four placements, touch interruption and the settled upper arrow against recorded SwiftUI geometry. Live native animation, wide-gamut color and system color panels still need comparison.

## Route commands and customize tools

[Field Notes](../../site/src/pages/showcase/notebook.astro) uses one action for the menu, button and shortcut. Import `@cloakyard/glassloom/commands.css` and supply an empty bar inside the app.

```js
import {mountCommands, placeCommandGroup} from "@cloakyard/glassloom";

const root = document.querySelector("#editor-app");
const pin = root.querySelector("#pin");
let pinned = false;
const groups = placeCommandGroup([{id:"notes",items:[]}], "notes", "after", {
  id: "actions",
  items: [{
    id: "pin", label: "Pin Note", shortcut: "Ctrl+Shift+P",
    run() {
      pinned = !pinned;
      pin.setAttribute("aria-pressed", String(pinned));
    },
  }],
});
const commands = mountCommands(root, {
  bar: root.querySelector("#bar"), menus: [{label:"Notebook",groups}],
});
pin.onclick = () => commands.invoke("pin");
```

**Keep adjacent menus reachable.** By default, `mountCommands` uses `touchPlacement: "native"`. A touch menu expands over its opener and can cover a neighboring button. The visible row then owns that tap. For a compact bar like [Field Notes](../../site/src/notebook.ts), opt in when mounting the commands.

```js
const commands = mountCommands(root, {
  bar: root.querySelector("#bar"),
  menus,
  touchPlacement: "avoid-overlap",
});
```

The panel keeps its native origin when the other openers are clear. On a collision it moves below or above the bar and long menus scroll. If neither side has space for a usable row, the native placement remains. Keep enough vertical room around the bar. Mouse and keyboard placement is unchanged. See the [adjacent menu checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-focus/adjacent/README.md).

An open menu follows its trigger when a banner loads above the bar or a font changes the layout. With `avoid-overlap`, it also checks the other triggers. A long menu keeps its scroll position when the bar moves, subject to the new scroll range and the focused row staying visible.

Use `before`, `after` or `replace` with the ID of an existing group. Command IDs and keyboard equivalents must be unique across the mounted set. Shortcuts use Ctrl, Meta, Alt and Shift in that order, followed by an uppercase key. On Apple devices Ctrl becomes Meta unless you supply an explicit `apple` shortcut. Keep a visible alternative for shortcuts the browser reserves.

You can mount the command root inside an open or closed shadow tree, including nested roots. Keep the opener and menu in the same tree. Arrow keys follow the focused item there. Escape restores the previous focus, and a tap outside closes the menu. See the [browser and simulator checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/shadow/README.md).

Pass `context` to return the active target. Each command can define `enabled(target)` and `run(target)`. With the menu closed, a shortcut or `commands.invoke(id)` reads the target once and passes that same object to both callbacks. The menu saves its target while it holds focus and rechecks availability after focus returns. A disabled shortcut stays available to the browser. Repeated keydowns never run the command again. The optional `element` on the target receives focus on dismissal. For `textEditingCommands()`, also supply `model` and `editor` from the editing example below. The group owns its clipboard. Use one group per application. Call `commands.destroy()` when unmounting.

You can share one Edit menu between a title input and a note textarea. Pasting into a title replaces each line break and tab with a space. The private clipboard retains the original text for the next paste into a note. The editor exposes `editor.singleLine` for commands that need the same distinction. While the input method owns the marked text, the menu leaves keyboard shortcuts to it.

When a device disconnects or a provider changes, call `commands.close()` even if the menu is closed or the replacement offers the same commands. A change during `context()`, availability checks, menu construction or focus restoration cancels the pending action. This includes shortcuts and `commands.invoke(id)`. An interrupted `commands.enabled(id)` returns `false`. Use `commands.close(false)` if focus is moving elsewhere.

Once `run` starts, your app owns the request. Invalidate it on device changes, ignore late results and release any resources they carry. The [camera example](../../site/scripts/device-import-fixture.mjs) stops every stream it receives, including one that arrives after cancellation. The [device replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/device-import/README.md) covers revocation and interrupted transfers.

Selected command labels and their keyboard shortcuts use white on `#0071ed` in both appearances. The [contrast check](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/device-import/commands/README.md#selection-contrast) measures 4.58:1 for both. Increased contrast darkens the fill to `#0064e1` in light mode and `#0052d2` in dark mode. Forced colors use the system’s `Highlight` and `HighlightText` pair.

To use a custom accent, set both colors on the menu. Your pair also applies under increased contrast. Check that it keeps small labels and shortcuts readable in each appearance. This example gives 5.37:1.

```css
.gl-command-popup {
  --selected: #0064e1;
  --gl-command-ink: white;
}
```

### Switch between commands and a panel

Load `commands.css` and `layout.css`. Use `mountMenuExtra` for an in-page status item. [Lightbox](../../site/src/lightbox.ts) lets the user switch between a menu of device commands and a panel for choosing a device. The example uses local samples and requests no hardware access.

For your own commands, pass a group and a function that returns the current provider. Keep unavailable actions in the group so the menu can show them as disabled. Supply a named dialog and an initial focus target inside it for panel mode.

```html
<section id="output">
  <div id="status"></div>
  <dialog id="output-panel" aria-label="Output">
    <form method="dialog"><button>Done</button></form>
  </dialog>
</section>
```

```js
import {mountMenuExtra} from "@cloakyard/glassloom";

function exportGroup(provider) {
  return {id: "output", items: [{
    id: "export", label: "Export",
    enabled: () => typeof provider()?.export === "function",
    run: () => provider()?.export?.(),
  }]};
}

let provider;
const root = document.querySelector("#output");
const extra = mountMenuExtra(root, {
  bar: root.querySelector("#status"),
  label: "Output",
  groups: [exportGroup(() => provider)],
  dialog: root.querySelector("#output-panel"),
  initial: root.querySelector("#output-panel button"),
});

function changeProvider(next) {
  provider = next;
  extra.invalidateCommands();
}
```

Call `extra.invalidateCommands()` on every disconnect, reconnect or replacement, even if the new provider offers the same commands. The controller closes an open command menu and cancels any action waiting for focus to return. It leaves an open settings panel in place. Pass `false` to skip restoring focus when the user is moving elsewhere. See the [held press and device tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/motion/README.md).

Use `extra.setPanel(true)` to show the panel on the next activation or `extra.setPanel(false)` to return to commands. A second `extra.activate()` dismisses the panel. Call `extra.destroy()` when unmounting.

Focusing an embedded editor keeps the panel open. Escape in a same-origin Help editor closes Help first. When the app is embedded in a same-origin page, moving to a field in that page dismisses Capture even if focus immediately returns. Focus stays outside if the user is already typing there. For an editor on a different origin, the browser owns its keystrokes. Keep a visible close control and a keyboard route back to the host. The fallback check runs every 100 ms while that editor has focus and can miss a brief exit into a cross-origin parent. See the [browser replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/README.md).

For a movable toolbar item, `toolbarDefault(item, {leading, trailing})` accepts two slot elements. Call `place("trailing")`, `place("hidden")`, `place("replace", otherButton)` or `place("leading")` to rearrange the actual control.

## Show progress or a gauge

Load `layout.css`. Use `progress` for completion of a task and `meter` for a reading within a range. Both controls keep their native role, label and value. No script is needed.

```html
<progress class="gl-progress" max="4" value="1" aria-label="Upload"></progress>
<meter class="gl-gauge" min="10" max="18" value="16" aria-label="Capacity"></meter>
```

Set the width in your layout. Both tracks are 4 CSS pixels high. On the 288 pt track measured in SwiftUI on iOS and iPadOS 27.3, these fractions fill 72 and 216 pt. To update either control, assign its `value` or call `setIndicator(control, value)`. Omitting `value` on `progress` keeps the browser’s indeterminate display.

Use `--gl-progress-height`, `--gl-progress-tint` and `--gl-progress-track` for both controls. The default tint and translucent track follow the active colour scheme. The gauge uses one tint across its entire range. If `low`, `high` or `optimum` conveys a warning, include it in visible text. Forced colours restore the browser’s own rendering.

## Link a stepper to progress

Load `layout.css`. The two buttons share a number field’s value, bounds and step size. Keep the field visible if people should also be able to type an amount.

```html
<label>Level <input id="level" type="number" min="0" max="4" step="1" value="2"></label>
<span role="group" aria-label="Adjust level">
  <button type="button" id="minus" aria-label="Decrease level">−</button>
  <button type="button" id="plus" aria-label="Increase level">+</button>
</span>
<progress class="gl-progress" max="4" value="2" aria-label="Level"></progress>
```

```js
import {mountStepper, setIndicator} from "@cloakyard/glassloom";

const field = document.querySelector("#level");
const progress = document.querySelector("progress.gl-progress");
const stepper = mountStepper(field, {
  decrement: document.querySelector("#minus"),
  increment: document.querySelector("#plus"),
  touchRepeat: true,
});
field.addEventListener("input", () => {
  if (Number.isFinite(field.valueAsNumber)) setIndicator(progress, field.valueAsNumber);
});
```

With `touchRepeat: true`, a short touch changes the value once on release. A longer hold starts repeating after about half a second. The first five steps are spaced 502 ms apart, the next 15 use 102 ms and later steps use 52 ms. Sliding to the other half reverses direction without restarting that clock. Leaving the group or cancelling stops new steps. Already delivered changes remain. Lifting after a repeat makes no extra edit.

By default a finger or pen commits on release in the original half. Crossing the divider cancels that tap. Pen input keeps this behavior with either setting. Mouse presses advance immediately and repeat after `repeatDelay` (500 ms), then every `repeatInterval` (100 ms). Leaving pauses repeat. Each edit emits native `input` and `change` events. Use a numeric step, including decimals. Mounting with `step="any"` in any letter case throws a `TypeError`. Switching a mounted field to that setting disables both halves until a numeric step is restored. Set the field’s `disabled` or `readOnly` property to block both directions.

An external `input` or `change` event stops a held repeat, even if it confirms the current value. Call `stepper.refresh()` after assigning a value without an event and `stepper.destroy()` before unmounting. Keep each button’s target at least 44 × 44 CSS pixels. Use `--gl-stepper-track` to adjust the stepper background.

## Reset a form in a shadow root

Load `layout.css` in the shadow root that contains the form. Insert the panel there **before** calling `mountSwitch`, `mountStepper` or `mountMediaSlider`. If a panel moves into another tree, call `destroy()` on each controller, move the panel, then mount the controls again.

A native `reset` event stays in the form’s tree. Controllers created on a detached panel outside that tree can miss the reset. The switch can keep its old tint, the stepper can show the wrong button as disabled and a held press can still commit on release.

To check the setup, start with the switch off and the number field at its minimum. Turn the switch on, advance the number to its maximum and click a native `<button type="reset">Reset</button>`. The switch should return to its off colour and the increment button should become available again. We checked an open shadow root in Chromium, Firefox and WebKit on macOS 27.3.1 using browser clicks and simulated touch events. Closed roots and physical touch remain unverified.

## Swipe a row and resize a sheet

Use `presentation.css` with a `.gl-swipe` wrapper and a full-width button. Provide the same action by keyboard. [Dispatch](../../site/src/dispatch.ts) moves focus to the next surviving message after archiving.

```js
import {mountSwipeActions, mountPresentation} from "@cloakyard/glassloom";

const dialog = document.querySelector("dialog.gl-sheet");
const grip = dialog.querySelector("#grip");
const sheet = mountPresentation(dialog, {
  grip, initial: grip, scroller: dialog.querySelector("#stops"),
  closeButton: dialog.querySelector("#close"), detents: [176,350,456],
  expandToEdges: true,
});
const row = document.querySelector(".gl-swipe");
const button = row.querySelector("button");
const swipe = mountSwipeActions(row, {
  button, activate: () => sheet.open(button),
  leading: [{label:"Pin", color:"#176458", fullSwipe:true,
    run:() => row.toggleAttribute("data-pinned")}],
});
```

Give the grip an accessible name. On touch devices its target is at least 44 CSS pixels tall. Sheet heights clamp to the visual viewport. Up and Down step through the stops. Page Up and Page Down move the scroll content. The wheel changes height at a scroll boundary. Escape during a drag restores the committed height.

Pass the element with `overflow-y: auto` as `scroller` to let a [fresh swipe at the edge](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/sheet-web/handoff/README.md) resize the sheet. Scroll to the bottom, lift, then swipe up to expand. At the top, pull down to shrink. A scroll already in progress stays with the browser. Start on plain content or the grip. Buttons, links, editors and nested scroll areas keep their gestures. Add `data-no-pull` to a custom control or its container to exclude it from touch resizing.

Use a second dialog with class `gl-cover`, a focus target and a close button to open a nested viewport cover. The cover keeps wheel and keyboard input out of the sheet beneath it. Use `sheet.open(button)` to name the return target. If your app moves focus to an editor during dismissal, [the editor keeps focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/modal-handoff/README.md). `onDismiss` runs once per session, even when a form with `method="dialog"` closes the sheet and you reopen it immediately.

A managed sheet uses an 8 px `margin` and a maximum width of 580 px. Put a short title inside the grip to make the whole heading draggable. Keep action buttons outside it.

When the software keyboard opens, the sheet fits the visible area and keeps the grip below the status bar. Glassloom accounts for an overlay keyboard even if the browser also resizes the visual viewport. If your host supplies a top safe area, set `--gl-sheet-safe-top` on the sheet in CSS pixels. It defaults to `env(safe-area-inset-top, 0px)`.

Below 700 px, the sheet reserves the bottom safe area inside its height. Include room for this padding when choosing detents. The default reads `env(safe-area-inset-bottom)`. Set `--gl-sheet-safe-bottom` if your host supplies its own inset. The sheet subtracts its margin before padding the content. The lower corners follow that clearance.

Use `expandToEdges: true` for a large compact sheet like [Dispatch](../../site/src/dispatch.ts). The default is `false`. The side and bottom margins shrink as you drag from the penultimate height to the tallest. At the top stop the bottom corners straighten and the full safe-area inset becomes padding. The width cap still applies. Lower stops keep their margins. If the keyboard clips the tallest height or the last two heights differ by no more than the margin, the sheet keeps floating. With `detents: [302,812]` on a 402 × 874 px viewport, the tall sheet occupies the full width from y = 62 to 874.

At viewport widths of 700 px and above, detents share a lower edge 20 px above the bottom by default. Taller stops can reduce that gap to the sheet margin. Set `--gl-sheet-extent: 640px` for a centred presentation area that expands for taller stops, or `100dvh` to use just the margin. Adjust the width and corners with `--gl-sheet-width` and `--gl-sheet-radius`.

Pulling past a stop moves the sheet with resistance while the accessible height stays in range. Release commits the nearest stop once and springs the visible edge into place. A [second drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/sheet-web/README.md) can catch the moving edge during opening or return. If the keyboard temporarily makes two detents the same height, the sheet restores your selected detent when space returns without firing `onChange`. Set `pullLimit` (112 CSS pixels) to zero to disable overtravel.

Sheets and full-screen covers slide up on opening. Other dialogs and `mountConfirmation` scale and fade in. Both mounts accept `spring: {duration: 320, bounce: 0.16}` (the defaults, in milliseconds for duration, plus a 25% settling tail). Use `spring: {duration: 0}` to skip the animation. Reduce Motion also skips it. Focus moves immediately and dismissal cancels any remaining animation.

For a centred two-action alert, give the dialog class `gl-confirmation` and put the two buttons in a `footer`. Mark a destructive button with `data-destructive`. Pass `entryScale` to `mountConfirmation` to change the initial scale (1.12). Alerts and sheets with `gl-translucent` can use CSS backdrop filtering. Increased contrast and reduced transparency retain a solid surface. This fallback samples the browser backdrop independently of the WebGPU and WebGL renderers.

Keep focus on the row while the actions are visible. A [direct press](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/focus/README.md) leaves the keyboard outline off. Arrow keys bring it back, Tab enters the actions and Escape returns to the row. If a [touch release arrives late](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/late-lift/README.md), the return starts no earlier than the last painted position. The input timestamps still decide whether the finger paused.

Leading and trailing follow the row's direction. The default action width is the larger of 88 CSS px and 3.75 rem. With a 32 px root font, each slot grows to 120 px. The tray stays within 80% of the row. An explicit `actionWidth` overrides text scaling. Supply a single width or set both edges independently, for example `actionWidth: {leading: 64, trailing: 88}`. Each width includes the space around the painted button. The [inset buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/appearance/README.md) keep the full slot as the hit target. Choose enough width for translated labels at the largest supported text size. The first action on an edge can opt into `fullSwipe: true`. Swipe distances use the row’s local CSS pixels, so scaling the list preserves the fraction of the row needed to commit. Leave it off for actions that need a separate confirmation tap.

By default a [full swipe](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/full/README.md) on touch arms at 52.5% of the row width after pickup. On a 360 px row with one action that takes 214 px of finger travel. Drag farther and the edge resists the pull. Mouse and pen use 65% without pickup. Pass `fullThreshold: 0.65` to keep the earlier threshold on all inputs. A custom threshold is a fraction greater than zero and at most one. The row must always expose at least the full tray before arming.

The action must already be armed before lift. Replacing that action or its callback during the drag cancels the commit. After a touch commit the row returns to rest if it remains mounted. Catching that return cannot repeat the action without another full pull. Dragging an open row shut cannot invoke the opposite action. A vertical gesture leaves scrolling to the browser. A full swipe cancels if the row moves, resizes, changes direction or becomes disabled before release. Losing capture or adding another contact also cancels it. Call `destroy()` when removing the controls.

A [fresh touch swipe](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/travel/README.md) reserves the first 25 CSS pixels. Pull past that point to open an action tray or pull back to close it. With a 75.5 px action slot, a 120 px drag stretches the row about 8 px past the open stop. On a fast full swipe the finger can reach the threshold while the row is still catching up. The tray must show the outside command before lift. Catch a moving row to continue from the visible position without another pickup. Mouse, pen and interrupted drags use a 40% threshold.

When a user [catches a committed row](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/interrupt/README.md), the outside command stays visible and inert during the return. Tapping the returning row or moving vertically does not reset that protection. A second command needs a fresh full swipe, measured from the new contact.

For a [two-action tray](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/contact/README.md), short pulls ease into motion even when the tray is wide. A [brief flick](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/contact/sweep/README.md) carries less speed into release on a wider row when it covers only a small fraction of the row. This affects the default touch animation. The destination and command thresholds stay the same. A single packet that crosses the whole tray can still reveal the outside action immediately. A [delayed pointer move](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/late-move/README.md) can change the destination without replaying motion that was already painted. To check for a backward step, set `direction` and `reversePx` in the [inspector trace](../../docs/agent-protocol.md#find-jumps-and-delayed-callbacks). Use the physical direction of travel, including in right-to-left layouts.

On a [moving release](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/speed/carry/README.md), the finger chooses the destination and the row settles from its visible position. The response adapts to the available tray width. A short tray picks up gradually and can travel a little past the stop before returning. The exposed buttons follow the moving edge. Catch a moving row to drag it directly. With [full swipe enabled](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/paired/README.md), the finger selects the action and the row carries its momentum into the return. An open button or the row’s Return shortcut cannot run a replacement command after the host changes the list. Close the row before changing its actions, then reveal it again to show the new labels.

The default return uses a 500 ms period with zero bounce and a 25% settling tail. Hold still for at least 100 ms before lifting to ease into the return over the first 67 ms. The hold keeps the current position even if the row is still catching up. Try all three widths in the [headless Inbox example](../../docs/agent-protocol.md#inspect-swipe-actions-in-inbox).

To track the finger directly and choose a custom return, pass `spring: {duration: 350, bounce: 0}`. Set `spring: {duration: 0}` or enable Reduce Motion to skip edge stretch and settling. Keyboard commands, `reveal(side)` and `close()` take effect immediately.

## Review a share request

[Postcard](../../site/src/pages/showcase/postcard.astro) uses `share.css` and an empty native dialog. Pass `mountShareLink(button, {dialog, item, onResult})` a function that returns either `{text}` or `{url}` with optional title, image and icon. The [iPhone and iPad share headers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-preview/README.md) prefer the icon when both are present. The same 64 × 64 preview slot tries the image if the icon fails to decode, then falls back to a text or URL symbol. Neither artwork file is sent. The browser receives the displayed text or HTTP(S) URL and optional title only when the user chooses a destination. The preview, Copy and the destination use the same canonical URL. Embedded credentials, control characters in URLs, NUL in plain text and malformed Unicode fail before the review opens. An invalid title falls back to the default preview. If the browser lacks a destination picker or clipboard writer, the corresponding action is disabled. The preview still shows the full selectable payload, including line breaks.

Inside a form, give the launcher `type="button"`. Supply the current draft in `item` each time the preview opens. Closing the dialog retires its Copy and Choose buttons, even if you [reopen it immediately](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-handoff/README.md). Call `destroy()` on the mounted control before replacing it.

`onResult` receives Cancelled, Copied, Failed or HandedOff. A handoff means the browser accepted the request. It cannot confirm delivery to a recipient. Clipboard and Web Share support depend on the browser, permissions, secure context and user activation. The [browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/postcard.json) exercises these branches through local adapters without publishing anything.

## Open a window or keep its controls in the page

[Writing Desk](../../site/src/studio.ts) shares saved titles and glass strength across documents. Each open editor owns its selection and undo history. Supply a host for inline scenes, a focus target for dismissal and optional trusted CSS for the blank popup document.

```js
import {createWindowGroup, showAlert} from "@cloakyard/glassloom";

const scenes = createWindowGroup(host, {
  returnFocus: openTools, detached: () => useWindows.checked,
});
const tools = {
  title: "Tools",
  mount({element, close, signal}) {
    const done = element.ownerDocument.createElement("button");
    done.textContent = "Done";
    done.addEventListener("click", close, {signal});
    element.append(done);
    return {focus: () => done.focus()};
  },
};
scenes.bindVisibility(openTools, "tools", tools);
reset.onclick = () => showAlert(scenes, "reset", {
  title: "Reset settings", message: "Remove saved settings?",
  accept: "Reset", destructive: true,
  onResult(accepted) { if (accepted) clearSettings(); },
});
```

Call `scenes.show(key, spec)` from a user action. Reusing the key raises the existing scene. The browser decides whether to grant focus, create a tab or open a separate window. When blocked or when `detached` returns false, the same controls mount in the host. Keep button equivalents for browser-reserved shortcuts. A destructive prompt ignores Enter until the user focuses an action.

Call `handle.minimize()` on the handle returned by `show` to keep an inline editor and its selection alive offscreen. While minimized, `isOpen(key)` stays true and `isVisible(key)` returns false. The next Show command restores the editor. Detached windows leave minimization to the browser and return false from `minimize()`. Use `hide(key)` to close and dispose of either kind of scene.

Set `utility: true` in the scene specification for tools that float over the active tab. The panel leaves keyboard focus in the editor when shown. Call `handle.focus()` to move focus to the tools explicitly. A utility stays in the tab even when `detached` returns true. It uses a manual popover where supported and an inline panel elsewhere. Deactivation temporarily hides the panel without changing its Show or Hide command.

Bind a toolbar button and a menu item to the same key with `bindVisibility`. Both follow `toggle(key, spec)`, minimization, restoration and title-bar close. The binding preserves a mounted glass button’s face. Wrap just the text in `<span data-gl-visibility-label>Show Tools</span>` to keep an adjacent icon in place. The [browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/window-scenes/README.md) checks these actions and the editor selection.

Each mount can return a `destroy` callback. Closing aborts its signal before disposal. [Dismissed alert buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/window-handoff/README.md) can no longer approve a request. If a callback opens a new editor or focuses another field, the closing scene leaves that focus intact. Call `scenes.destroy()` when removing the host.

## Launch a document library

Import `@cloakyard/glassloom/documents.css`. Give the launcher an empty element inside `.gl-documents > .gl-doc-board`. The library and launcher can also run without a GPU. [Folio](../../site/src/pages/showcase/folio.astro) connects the controls marked with `data-gl-lens` to the same glass surface as [Quill](../../site/src/pages/showcase/quill.astro).

```js
import {createDocumentLibrary, mountDocumentLaunchView} from "@cloakyard/glassloom";

const library = createDocumentLibrary();
const launcher = mountDocumentLaunchView(document.querySelector("#launcher"), {
  library,
  templates: [{name: "Plan.txt", text: "Route, timing and supplies"}],
});
```

Choose **Import** and **Choose from device** to read UTF-8 text or Markdown files up to 64 KiB each. The library checks every file before adding any to the Inbox. A duplicate name, unsupported extension, decoding failure or cancellation leaves the entire batch out. Names compare in NFC and lowercase within each folder. From another file picker, pass its `files` to `await library.importFiles(files, {signal})`.

**Export** makes an in-memory copy on the Shelf. Rename keeps the extension. Move transfers a saved file from the Shelf to the Archive. Forget removes only a recent entry. Use **Download** in the file list to keep the original bytes on disk. The library never changes the files you picked. The app clipboard copies decoded text. Call `launcher.destroy()` to close the dialog and detach the controls.

Use the optional `prepareDraft(file, {signal})` callback to check a template before opening an editor. Return `false`, or resolve a promise to `false`, to cancel. A thrown error appears in the status line. While the callback runs, **Cancel** or Escape on the launch bar aborts the signal and restores the template button. Destroying the launcher aborts the signal too. A cancelled callback cannot open a document later.

Pass `onOpen(file)` to receive a new draft, pasted text, the first file in an import or an explicit selection from Recent or Files. The initial template preview and file management operations do not call it. To connect the [editor below](#edit-several-drafts), assign a key to each immutable file object. Reopening the same file then brings back its working edits. Two drafts with the same template name stay separate.

```js
// Add onOpen to the options above. Here drafts and editor are the
// document group and text editor from the next section.
const keys = new WeakMap();
let nextKey = 0;
function onOpen(file) {
  if (!keys.has(file)) keys.set(file, "note-" + ++nextKey);
  editor.setDocument(drafts.open(keys.get(file), file.text));
}
```

Editing or saving in the group keeps a separate working copy in this session. Renaming or moving an item in the library creates a new file object. Keep a separate persistent identifier in your app if a document needs to follow a file across those operations or survive a reload.

The [Folio replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/folio.json) compares file names with the [macOS recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/folio/mac/disk.tsv) after each step. Four downloads per run check the bytes after file operations. A separate upload includes a UTF-8 signature, CRLF, an emoji and literal HTML. The test checks that the text stays inert and the bytes survive removing the recent entry.

## Edit several drafts

Place a native `<textarea id="notes" aria-label="Notes"></textarea>` inside a `div.gl-text-editor`. The text area handles keyboard and touch input. An aria-hidden layer paints the styled runs using the same fixed-width grid.

Set `dir="auto"` on the text area to choose a writing direction independently for each paragraph. Use `dir="rtl"` or `dir="ltr"` to set one direction for the entire field. The formatting layer follows changes to this attribute without remounting the editor. For notes that mix Arabic and English paragraphs, pair `dir="auto"` with `createTextDocument(text, {alignment: "start"})`. Each paragraph then starts at its own leading edge. The default alignment remains `"left"`. Call `editor.run(doc => doc.align("end"))` to use trailing edges, or pass `"left"`, `"center"` or `"right"` for a fixed alignment.

Typing over selected text and continuing within one second creates a single undo step in a multiline editor. Undo places the caret after the restored text, including a committed input method replacement. Cut and paste commands preserve the previous range. Plain drafts allocate formatting storage only after the first style change.

```js
import {createDocumentGroup, mountTextEditor} from "@cloakyard/glassloom";

const drafts = createDocumentGroup();
const note = drafts.open("first", "Blue ink");
const editor = mountTextEditor(document.querySelector("#notes"), note);
editor.run(doc => {
  doc.select(0, 4);
  doc.format("bold");
  doc.save();
});
editor.setDocument(drafts.open("second", "New draft"));
editor.setDocument(drafts.open("first"));
```

For one document, use `createTextDocument(text, {historyLimit: 80})`. Line endings normalize to LF. Selections use UTF-16 offsets with an exclusive end, like a text area. Use `editor.run` to update the model and restore focus. Commands include `format` (bold, italic, underline or plain), document-wide `align`, literal `find` and `replaceAll`, `undo`, `redo`, `save` and `reset`. Pass `{onChange: doc => …}` as the third argument to `mountTextEditor` to update controls on selection or text changes. Call `editor.destroy()` when removing the editor.

`replaceAll(query, replacement)` returns the number of changed matches. If the replacement equals the query after line endings normalize, the count is zero. Formatting, selection and undo and redo history stay intact.

Switching keys keeps separate selections and undo histories. Calling `editor.setDocument(next)` during composition discards the uncommitted preview. The new draft accepts edits immediately even if the browser delays `compositionend`. Let the input method commit before switching if the current draft should keep that text. `drafts.close(key)` returns false on unsaved changes. After confirming with the user, pass `{discard: true}` to close and restore the last save. Reopening a closed document starts a fresh history. Quill's Save lasts until reload. Download exports plain text. Cut and Paste buttons use app-local text, while the browser handles native clipboard shortcuts.

The text editor and Search watch the visual viewport while focused. If the browser reports a keyboard covering the active line, the editor scrolls inside the field first, then a containing scroll panel or the page if necessary. Keep space to scroll around fields near the bottom of a fixed panel. The active end of a backward selection is its start. Browser zoom and keyboard overlay settings stay under the user’s and app’s control. Call `destroy()` on unmount to remove listeners and cancel pending work.

The [Quill replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/quill.json) checks the [desktop edits](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/quill/mac/edits.tsv) in both appearances. Page movement, dragging and soft wraps depend on browser font metrics. The draft comparison checks focused text and explicit selection against [Writing Desk](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/studio/linux/x11/1/observations.json). Chromium exercises composition and undo. In a 390-pixel viewport, a double tap selects Blue. The test applies bold, swipes inside the editor, waits for scrolling to settle and checks that the styled layer and the native field stay aligned through undo. Emulated taps and composition leave physical selection handles, real candidate windows, mixed writing directions and assistive range geometry open.

## Animate a scene and refresh its image

[Daybreak](../../site/src/daybreak.ts) at `/showcase/daybreak/` shares one elapsed time between a numeric keyframe track and a sequence of labels. The scene draws its moving mesh under the shared glass surface. A separate glass surface holds the playback controls so moving the sun does not repaint the buttons.

```js
const track = createKeyframes([112, 158], [
  {to: [352, 80], duration: 600},
  {to: [592, 158], duration: 600},
]);
const labels = createPhases([
  {value: "First light", duration: 450},
  {value: "High noon", duration: 450},
  {value: "Afterglow", duration: 300},
]);
const clock = createTimeline({
  duration: track.duration, interval: 50,
  render({elapsed}) {
    sun = track.sample(elapsed);
    badge.textContent = labels.sample(elapsed).value;
    surface.invalidate();
  },
});
clock.seek(0);
clock.play();
```

Durations are milliseconds. Omit `interval` for display cadence. A late tick samples current time. Call `pause()`, `seek(ms)` or `play()` to control playback and `destroy()` on removal. System Reduce Motion or `setReduced(true)` finishes automatic playback and still allows explicit seeks. Sample the return track from zero after `track.retarget(clock.elapsed, {to: [112, 158], duration: 600})`. Supported curves are `smooth`, `linear` and `hold`.

`createMeshGradient(columns, rows, colors)` returns a function taking pixel width, pixel height and row-major normalized coordinate pairs. Pass each color as `0xRRGGBB` or `[0xRRGGBB, opacity]`. The outer vertices must follow the unit square and each cell must remain convex. The result is an `ImageData` with premultiplied perceptual interpolation and straight-alpha output.

```js
const images = createAsyncImage(({image, phase}) => {
  currentImage = image;
  status.textContent = phase;
  surface.invalidate();
});
const refresh = () => images.refresh("coast", async signal => {
  const response = await fetch("/coast.png", {signal});
  if (!response.ok) throw new Error("Image request failed");
  return response.blob();
});
const pull = mountRefreshable(viewport, {
  refresh, enabled: () => images.state.phase !== "loading",
  progress: fraction => { bar.style.width = 100 * fraction + "%"; },
});
refreshButton.addEventListener("click", refresh);
```

`refresh` declines concurrent work. `load` replaces an active request. Both accept an image URL, blob or producer receiving an abort signal. The last decoded image and its key survive cancellation and failure. [Cancelled requests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/async-image/README.md) resolve to `false`. Pass the abort signal through to your producer so it can stop work promptly. Use `clear()` when [replacing a file](#revoke-artwork-before-switching-files). Keep cross-origin assets readable by canvas. Call `cancel()` to interrupt loading and `destroy()` on both controllers at teardown.

Attach the gesture to a bounded region and provide a keyboard-accessible Refresh button. In the default `response: "release"` mode, the [pull controller](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/refresh-handoff/README.md) clears progress before calling `refresh()`. Cancelling, disabling or removing the view in that final `progress(0)` callback also cancels the pending refresh. The default pull threshold is 64 local CSS pixels, including inside a scaled container. A downward drag must start at the top. Move sideways, add another contact, release below the threshold or press Escape to cancel. A window resize or removal of the original contact target also cancels a pull. Mark additional interactive regions with `data-no-pull`. The [browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/daybreak.json) uses simulated contacts. Physical touchscreens and trackpad momentum remain open.

### Follow a finger through a refresh

Use `response: "elastic"` to begin the action during a pull, as in the [SwiftUI measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/refresh-handoff/response/README.md). Keep the scrolling viewport stationary. Translate a child that contains the rows. Give keyboard and assistive users a Refresh button that invokes the same action.

```js
const pull = mountRefreshable(viewport, {
  refresh,
  enabled: () => images.state.phase !== "loading",
  response: "elastic",
  progress(fraction, travel) {
    bar.style.width = 100 * fraction + "%";
    rows.style.transform = travel ? `translateY(${travel}px)` : "";
  },
});
```

Use the second argument to `progress` as the row displacement in local CSS pixels. After pickup, the first 60 px track the finger. Further travel meets resistance based on the pane height. When the pull crosses the threshold, the action starts once. Holding still keeps the rows in place. Pulling farther briefly eases resistance, then restores it smoothly on long pulls. Use the supplied displacement directly, even if the request completes before lift.

Retreating after activation leaves the request running. Use `images.cancel()` to stop an active request. Keep the default `response: "release"` if retreating before lift should prevent a refresh. The [loading comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/refresh-desktop/loading/README.md) shows where the smooth transition still differs from SwiftUI’s abrupt change in content inset.

- **Pickup** defaults to 10 px for pointers and compact layouts. Touch on a viewport with both dimensions at least 700 px uses the early moves to estimate pickup, with 15 px as the fallback. Set `pickup` in local pixels for a fixed allowance.
- **Activation** normally takes another 86.5 px beyond pickup. Set `threshold` for an explicit total distance from first contact. Pickup is capped at half an explicit threshold.
- **Release** calls `progress(0, travel)` while the [spring returns to rest](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/refresh-handoff/return/README.md). Use the second argument to position the rows even when the first is zero. Grabbing the rows again keeps their current position and starts a fresh pull. Cancellation, reduced motion and `animateReturn: false` reset the offset immediately with `progress(0, 0)`.

## Draw paths and test their contents

[Paths and nested corners](../../site/src/pages/showcase/paths.astro) at `/showcase/paths/` uses native `Path2D` contours in a fixed drawing coordinate system. Set the canvas CSS dimensions independently of its backing pixels.

```js
const parent = createContainerShape({x: 0, y: 0, width: 160, height: 128}, 38);
const child = {x: 8, y: 8, width: 144, height: 112};
const scene = mountCanvas(canvas, {width: 160, height: 128, draw(layer) {
  layer.fill(parent.concentric(child), "#1fcc80", {id: "tile"});
}});
canvas.onclick = e => select(scene.hitTest(e.clientX, e.clientY));
```

For a rounded rectangle, `relative(child)` subtracts the smallest edge gap from each radius and clamps to the child size. Pass a number for equal radii or an object with `topLeading`, `topTrailing`, `bottomLeading` and `bottomTrailing`. The third argument to `createContainerShape` accepts `{direction: "rtl", style: "continuous"}` for mirrored continuous corners. Defaults are left to right and circular. Use `{shape: "circle"}` or `{shape: "capsule"}` for a shape sized from the child. Both ignore the radius argument. The explicit `concentric(child, minimum)` method makes a continuous rounded rectangle. Each corner uses the larger adjacent inset. Supply a nonnegative minimum radius, which defaults to zero. The shorter side of the child limits the result.

For a glass child backed by a DOM element, use [automatic frame inheritance](#inherit-corners-from-a-frame). For an offscreen drawing, call `parent.concentricRadiiIn(child, 12)` to get the four physical radii in clockwise order, starting at the top left. Both rectangles must use the same coordinate system.

To inherit the nearest container, wrap a group in `layer.container(parent, group => ...)` and call `group.relative(child)` inside it. Keep parent and child frames in the same drawing space. Wrap the whole group in `translated(x, y, paint)`, `transformed([a,b,c,d,tx,ty], paint)` or `clipped(path, paint)` to position or mask it.

```js
layer.stroke(path, "#1fcc80", 10, {
  id: "route", cap: "round", join: "round", dash: [24, 16], dashPhase: 7
});
```

Interactive fills and strokes need an `id`. Hit tests follow reverse paint order and preserve the original [clip, stroke style and transform](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/shape-parity/README.md). Set `rule: "evenodd"` on a fill for alternating holes. Provide accessible HTML actions for interactive regions.

Call `redraw()` when content changes and `destroy()` when removing the canvas. The default draws at device scale up to 3×. For fine strokes, `minRasterScale: 2` or `4` allocates a separate raster before downsampling. The [SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/paths.json) uses 4× internally for a 560 × 360 CSS pixel drawing, about 12.3 MiB of extra RGBA storage.

### Reuse artwork in a Canvas

When several marks appear together, draw the source once and apply opacity and blending to the complete symbol. The [SwiftUI Canvas comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/canvas/README.md) shows how compositing the individual shapes changes their overlap.

```js
const emblem = {
  width: 56, height: 44, version: 0,
  paint(ctx) {
    ctx.fillStyle = "#4080ff";
    ctx.fillRect(0, 0, 44, 32);
    ctx.fillStyle = "#ff8040";
    ctx.fillRect(18, 12, 38, 32);
  },
};
const scene = mountCanvas(canvas, {width: 200, height: 144, draw(layer) {
  layer.symbol(emblem, 12, 18, {id: "first"});
  layer.symbol(emblem, 52, 36, {id: "second", opacity: 0.75, blendMode: "multiply"});
}});
```

The position is the upper-left corner in local drawing units. A symbol receives an isolated 2D context in those units. Reuse the same object for subsequent frames. Changing its size, its `paint` function or its `version` rebuilds the cached image on the next draw. When the callback reads a changed palette, increment `emblem.version` and call `scene.redraw()`. The browser also rebuilds the cache after a raster resize.

An `id` makes the symbol's rectangular bounds interactive. Set `emblem.hitPath` to a local `Path2D` to restrict the active area. Zero opacity disables the stamp and its region. Supply accessible HTML buttons for the same actions and an accessible name for the drawing.

## Draw a surface

For direct WebGPU integration, place an output canvas between the backdrop and the HTML controls. Keep the controls on an opaque background until the first draw succeeds. Supply an origin-clean, opaque canvas or ImageBitmap. The renderer cannot sample arbitrary elements behind a page.

```js
import {createGlassRenderer, loadShader} from "@cloakyard/glassloom";

const fallback = () => { output.hidden = true; };
let renderer;
try {
  renderer = await createGlassRenderer(output, await loadShader(), fallback);
  if (renderer) {
    renderer.draw(backdrop, {
      x: 24, y: 32, width: 248, height: 76, radius: 38,
      scale: backdrop.width / backdrop.clientWidth,
      strength: 0.5, dark: false, contrast: false
    });
    output.hidden = false;
  } else fallback();
} catch {
  fallback();
}
// On unmount, call renderer?.destroy().
```

Use the same CSS dimensions for both canvases. Positions and lengths are in CSS pixels relative to the source. Strength runs from Clear at 0 through Regular at 0.5 to Frosted at 1. Each lens supports circular or continuous corners, bend, brightness, rim, highlight, halo and saturation. The renderer builds up to four smaller texture levels on the GPU and reuses them until the backdrop dimensions change. Draw again after changing the source, size or material.

The [example host](../../site/src/web-scene.ts) coalesces changes into animation frames. It preserves native controls and switches to an opaque panel on device loss, forced colors or reduced transparency. When an active device fails, the renderer releases its resources and calls the error handler with `"device-lost"` as the second argument. The host attempts one replacement per page. A second loss or failed setup leaves the form opaque.

The [Chromium recovery check](../../site/scripts/test-web.mjs) destroys the first SwiftShader device and holds the replacement while a keyboard edit changes the volume. The edit and focus survive the next draw. The next six idle animation frames submit no GPU work. After the second loss, the same slider accepts another edit on the opaque panel. This exercises explicit device destruction. Physical adapter resets and driver failures remain open.

## Layer glass over scrolling content

Try [Glass in motion](../../site/src/pages/showcase/layers.astro) at `/showcase/layers/`. Scroll inside the mountain scene, select Stripes and swap the order. Only the front group should bend the symbols below it. Change the gap to separate the circular members. The [demo host](../../site/src/layers.ts) redraws the backdrop at the visible scroll position.

Pass an array to `draw` in back-to-front order. An empty array copies the backdrop. For example, to draw a pair behind a continuous panel, use two entries in the same call.

```js
const scale = backdrop.width / backdrop.clientWidth;
renderer.draw(backdrop, [
  {x: 32, y: 32, width: 96, height: 44, scale,
   group: {members: 2, spacing: 32, shadow: 1}, foreground: symbols},
  {x: 104, y: 48, width: 160, height: 72, scale,
   radius: 22, continuous: true, clip: {x: 0, y: 0, width: 240, height: 144}}
]);
```

Supply `symbols` as a transparent, origin-clean canvas or ImageBitmap. It fills the first layer's bounds. Paint only the artwork that later layers should refract. Use HTML for accessible actions and an opaque fallback. A clip limits writes to the given rectangle in canvas-relative CSS pixels. The lens can still sample outside that rectangle.

To share a backdrop, submit the controls together. Both renderers track every write since the last snapshot, including foreground art. Before a later lens can sample one of those writes, the renderer refreshes the changed rectangles. A clip limits the output only. A fractional keyline can extend beyond the layout bounds by half a device pixel plus 0.55 CSS pixels.

In the [ordered replay](../../site/scripts/capture-web-glass.mjs), four separate 96 × 50 controls at 1× share a single backdrop. Clear needs one WebGPU texture copy and one render pass. WebGL 2 presents the background with one blit and draws the glass without mipmaps. Regular uses three downsampling passes and one glass pass on WebGPU, or one mipmap generation on WebGL 2. These command counts exclude external image uploads.

For an unkeyed full frame, the renderer skips earlier writes outside the sampling bounds of all remaining layers. WebGPU filters all changed rectangles at a given level in one pass. WebGL 2 blits each required write back into the sampling texture. With a stable backdrop key, the first draw preserves all lower writes for future movement.

| Four Regular controls with foreground artwork | WebGPU passes | WebGPU copies or WebGL 2 blits | WebGL 2 mipmap builds |
| --- | ---: | ---: | ---: |
| Frosted panel over the first pair | 18 → 9 | 5 → 4 | 2 → 2 |
| Frosted panel over the full row | 18 → 9 | 5 → 5 | 2 → 2 |
| Partial panel followed by a wider clipped lens | 23 → 14 | 6 → 6 | 3 → 3 |

These counts compare [the previous renderer](https://github.com/cloakyard/glassloom/tree/4edb625f/ports/web) with the current one on Chromium 160 and SwiftShader. The partial panel can sample the third control through the filter margin. The wider lens needs the fourth control too. All three cases matched the full ordered draws on both renderers. Run the `--batches` commands below to repeat the checks.

A stack can also change filtering depth as it draws. WebGPU builds each level just before its first reader, refreshes changed regions through its last reader and then stops updating it. WebGL 2 regenerates from the base only to the depth of the current batch. Each frame starts with a fresh base image.

For five overlapping controls with only the middle one Frosted and the others Clear, Chromium 160 on SwiftShader submitted nine WebGPU render passes, down from 25. WebGL 2 generated mipmaps once, down from five times. Both still copied five times. A Regular → Clear → Frosted → Clear → Regular stack used 21 WebGPU passes and three WebGL generations. The [previous renderer](https://github.com/cloakyard/glassloom/tree/8353a523428e544a99e9b8ce9f803472b67d5600/ports/web) used 25 and five respectively. These are command counts. Device timing remains open.

The [pixel check](../../site/scripts/capture-web-glass.mjs) compares direct WebGL 2 draws with a fresh background per layer. For joined circles and WebGPU it forces a full initial copy, including a full first draw of each WebGPU mip level. Both renderers matched their references byte for byte across four scales, including clipped lenses, an edge group and an empty frame after presentation.

### Browser backdrop copy area

For unkeyed full frames, WebGPU uploads the image to the output frame and copies the combined sampling area into a texture. WebGL 2 uploads directly to the sampling texture and blits the background to the canvas. Joined circles use an intermediate target and a cropped first copy. With a stable backdrop key, WebGPU also starts in the sampling texture and copies the full background to the canvas to enable reuse from the first move.

[Chromium on SwiftShader](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/sample-regions.json) drew two 91 × 38 pt controls at 2× in a 1920 × 1080 frame. The table counts pixels copied into the initial sampling texture. It excludes the artwork upload and the 2,073,600-pixel WebGL 2 presentation blit.

| Material | WebGPU | WebGL 2 |
| --- | ---: | ---: |
| Clear | 176,960 | 0 |
| Regular | 118,020 | 0 |
| Frosted | 473,124 | 0 |

With Playwright and Chromium installed, run the following from the repository root. Each directory holds `browser.json` and `sample-regions.json`.

```sh
mkdir -p target/sampling/webgpu target/sampling/webgl
node site/scripts/capture-web-glass.mjs target/sampling/webgpu --regions
node site/scripts/capture-web-glass.mjs target/sampling/webgl --regions --webgl
```

For the SwiftUI and Metal comparisons, run `python3 scripts/verify-web-glass.py --capture` and repeat with `--webgl`.

WebGPU and WebGL 2 retain the 28 packed material values per draw slot. The [browser check](../../site/scripts/capture-web-glass.mjs) draws four live surfaces, changes the backdrop, repaints the foreground in place, moves one lens, changes one strength and reverses the order. Each renderer uploaded 448 material bytes on first draw, zero for each artwork update, 112 for each single control change and 448 on reversal. These counts exclude image uploads. Mutable canvases still refresh on every draw.

The [four-layer sweep](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/filtering.csv) covers every ordering of Clear, Regular and Frosted, including repeats. On Chromium 160.0.8195.19 with SwiftShader, 67 of 81 stacks used fewer WebGPU passes (1,544 → 1,196 total) and 64 used fewer WebGL 2 mipmap builds (320 → 216 total). The rest used the same number. Each case still copied four times and matched the ordered reference byte for byte. The CSV lists strengths in paint order, with `8353a523` as the baseline and `bf286ec3` as the new renderer.

To check all 81 orderings and their command counts, run the longer sweep separately.

```sh
mkdir -p target/stack-gpu target/stack-gl
node site/scripts/capture-web-glass.mjs target/stack-gpu --batches
node site/scripts/capture-web-glass.mjs target/stack-gl --batches --webgl
```

A group uses the short side as its circle diameter and distributes the centers evenly along the long side. Set `vertical: true` for a column. Geometry determines the gap. The `spacing` value controls how far the join extends. Optional `shadow`, `filter`, `falloff` and `diffusion` use the desktop range of 0 to 1 and default to 0. A continuous rectangle and a circular group are separate shapes.

For DOM layout pass `layers: [{target, material}, …]` to `mountSurface` in place of the single target and material. Each material function receives the target's bounding rectangle and device scale. Supply `scrollSource` to invalidate on native scrolling. The host batches updates and observes the original targets for size changes. Reverse the array and call `invalidate()` to swap the paint order. Keep the fallback's CSS stacking order in sync.

## Add a glass button

Load `layout.css` and put the button’s contents inside a single span. The span carries the glass and the label. The native hit area stays fixed.

```html
<button type="button" id="listen"><span>Listen</span></button>
```

```js
import {mountGlassButton} from "@cloakyard/glassloom";

const listen = mountGlassButton(document.querySelector("#listen"), {
  invalidate: () => surface.invalidate(),
});
// Include listen.layer in the layers passed to mountSurface.
```

For a solid button, omit the options and the surface. Attach the action to the button’s native `click` event. Use `disabled` to prevent activation. A press that survives through release keeps the browser's native click and form submission. Changing a panel to hidden, inert or disabled during the press cancels the action even if the panel reopens before release. Use `listen.cancel()` to revoke a pending pointer or Space press when the action changes. A held Return fires once. A fresh press, explicit `button.click()` or drag out and back can still activate the button.

Touch and pen grow the longer dimension of the face by about 16 CSS pixels. The label scales with it. To keep a fixed ratio across sizes, pass `touchScale: 1.13` for the previous behavior. Mouse and keyboard use `pointerScale` (1). A finger can move up to [64 CSS pixels past either side](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/exits/README.md) before pressure fades. The vertical margin remains 60 CSS pixels. This margin affects feedback only. The browser decides whether to activate the button or start scrolling.

On touch, the tint responds immediately and the face grows gradually. A brief tap can end before the growth is visible. From rest the face reaches about 63% of its full growth in 150 ms. A settled face returns on a 380 ms spring with 0.48 bounce. Lift while the face is growing and a stiffer spring slows that rise, preserving the size and speed at lift. A second touch keeps the incoming size and speed. When the face is still enlarged and moving slowly, it rises faster. [Compare rapid taps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/README.md#earlier-rapid-re-grips). Reduce Motion keeps the colour change and skips scaling.

If you switch from touch to a mouse or keyboard while the face is still raised, the glass finishes its return. A new grip can catch it partway down, including during the slight compression below rest. A change of input preserves the face’s current scale and speed without enlarging its hit area. [See the interruption tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/controls/README.md#changing-input-on-a-moving-button).

By default, Escape cancels a held pointer or Space press and stops at the button. If a dismissible container handles the same Escape, pass its element as `escapeOwner`. The button cancels the press first, then lets the key continue to the owner when it is on the event path. The container owns dismissal and focus restoration.

For a custom navigation button, pass `navigation: true` to [`mountGlassButton`](button.mjs). The face uses a 260 ms spring with 0.38 bounce for a finger press. Search, Back and Close use this response automatically. It keeps the same tint, return and hit area as a standalone button. Pen, mouse and keyboard retain their usual response. A custom `touchScale` or `spring` takes precedence.

The touch tint and pen use a 450 ms spring with 0.22 bounce and a fixed 380 ms return with 0.48 bounce. Mouse and keyboard use 230 ms, 0.2 bounce and a 270 ms return. These springs have a 72 ms minimum lift. Setting either `touchScale` or `spring` makes touch scaling follow the tint spring too. Tune `spring` with `duration`, `bounce`, `releaseDuration`, `releaseBounce` and `minimumLift`. Feedback never delays activation. Call `listen.cancel()` to end feedback or `listen.destroy()` before removing the button.

## Match a value picker to a tab bar

Use `mountTabDock` for destinations and `mountPicker` with `dock` for a setting that should look and move like the adjacent tabs. Both use the same plate, lifted lens, drag and release springs. The picker exposes checked radio buttons and keeps its own keyboard behavior. Arrow keys preview a value, Space or Enter commits it and Escape cancels it.

Load `layout.css` before `editor.css`. Give each group one wrapper with a direct radiogroup section. Omit the `gl-segmented` class and give the wrapper enough space for a 44 px target per option plus the two 4 px insets.

```html
<div id="finish">
  <div data-gl-section="material" role="radiogroup" aria-label="Material">
    <button type="button" role="radio"><span>Clear</span></button>
    <button type="button" role="radio"><span>Regular</span></button>
    <button type="button" role="radio"><span>Frosted</span></button>
  </div>
</div>
```

Measure both bars against the same container. If one measures a narrow gallery and the other measures the viewport, they can choose different springs and lens sizes in landscape or a split window. [Aperture](../../site/src/aperture/app.mjs) uses these settings for a full-window scene.

```js
let surface;
const adaptive = {
  container: document.documentElement,
  breakpoints: {tablet: 760, shortHeight: 500},
  invalidate: () => surface?.invalidate(),
};
const rail = {plateInset: 0, selectionOutset: 0};
const dock = mountTabDock(tabs, {adaptive});
const group = document.querySelector("#finish [role=radiogroup]");
const picker = mountPicker(group, index => {
  picker.update(index);
  setMaterial(index);
}, {...rail, dock: adaptive});
picker.update(0);
surface = mountSurface({
  ...options,
  layers: [...tabDockLayers(dock, rail), ...picker.layers],
});
```

Supply your tab wrapper, surface options and `setMaterial` callback. The zero insets keep the plate flush and the selection padding consistent. For matching pressure feedback, use the same wash colors on both wrappers or leave both at their defaults. During renderer startup or failure a held picker keeps its lifted bounds. Explicit opaque mode and Reduce Motion still apply. For icons, supply an accessible name, visible SVG and `paintIcon(context, button, selected)`. Destroy the surface, picker and dock when removing the view.

## Navigate Settings

[Preferences](../../site/src/preferences.mjs) coordinates the switch, number field, sound picker and volume range. [Library settings](library-settings.mjs) uses the same picker and switch. To use them separately, load `layout.css` from the Web package and import `mountPicker` and `mountSwitch` from `@cloakyard/glassloom`.

```html
<div class="gl-segmented" role="radiogroup" aria-label="View">
  <button type="button" role="radio">Playing</button>
  <button type="button" role="radio">Queue</button>
  <button type="button" role="radio">Favorites</button>
</div>
<label>Repeat <span><input type="checkbox" role="switch" id="repeat"></span></label>
```

```js
const group = document.querySelector(".gl-segmented");
const picker = mountPicker(group, index => picker.update(index));
picker.update(0);
const repeat = mountSwitch(document.querySelector("#repeat"));
```

- The [picker](picker.mjs) has one tab stop. Arrows preview, Space commits and Escape cancels. Call `picker.update(index, disabledIndices)` when the selection or availability changes. A finger can drag the selected segment. In a vertically scrolling panel, starting on a different segment dims the label under the finger. Drag across the strip to change the landing choice. The lens stays on the selection until lift. Outside a scrolling panel, tap an unselected segment to activate it. Releasing over a disabled option or past either end cancels. Mouse and pen can slide from any enabled option. Keep the same buttons in order for the lifetime of the picker. Removing or disabling an option cancels an active drag, even if it returns before lift.
- To remove a segment from the layout, set its radio button’s `hidden` property. The other segments share the space. The callback and `update` keep the original indices, so hiding the middle of three options leaves indices 0 and 2. Hiding the selected option clears the lens until a visible option is selected or restored. Use `disabledIndices` to reserve the space for an unavailable option.
- The [switch](switch.mjs) keeps the checkbox, its label and native change events. Starting on the exposed rail in a vertically scrolling panel toggles once on release, even after sliding back over the original thumb. For a thumb drag, a horizontal touch moving at most `tapTravel` (10 CSS pixels by default) still toggles on release. Once you drag farther, reaching the midpoint with a finger previews the opposite value from either side. Lift there to commit, or drag back past the midpoint before lifting to keep the previous value. Call `repeat.refresh()` after setting `checked` directly. For the two settings controllers, add `data-gl-switch` to the wrapper to opt in.
- Set `dir="rtl"` or `dir="ltr"` on the checkbox to override the surrounding switch direction. Otherwise the thumb follows the wrapper. Mirroring the rail during a drag cancels that drag.
- Keep each segment at least 44 CSS pixels wide. Both controls reserve 44 pixels vertically and leave pinch zoom available. Call `destroy()` on each controller when removing the view. For a switch in a custom element, [mount it inside the form’s shadow root](#reset-a-form-in-a-shadow-root).

In a vertically scrolling panel, swipe up promptly to scroll. Hold anywhere on the switch or an enabled segment first and the control keeps the vertical drag. Lifting after a straight upward drag toggles the switch once or leaves the picker unchanged. A held drag from the selected face can still land on another segment by moving sideways above the strip. Glassloom checks whether the first 10 CSS pixels of travel took at least 150 ms from touch down, using intermediate samples when available. This approximates the SwiftUI handoff. The browser can still cancel the contact.

For refraction, pass `{invalidate: () => surface.invalidate()}` as the final options argument to both mounts. Include `...picker.layers, ...repeat.layers` in the surface’s ordered layers. Supply the backdrop in full or overlay mode. A separate glass panel is optional. Changing the layout direction mid-drag cancels the gesture. The picker lens normally refracts one line of plain text per segment. For SVG symbols or photos, pass `foreground: "dom"` alongside `invalidate`. The lens still follows the drag and refracts the backdrop. The original buttons keep their icons, thumbnails and accessible names throughout pickup. This mode skips the text canvas. See [Aperture](../../site/src/aperture/app.mjs) for both modes. Keep the controls above the canvas without an intervening opaque fill. The layers paint only during lift. Without a surface the controls use CSS.

Buttons, switches, segmented pickers and media sliders share a motion clock. Touch pressure, travel and release use the event timestamps. A frame arriving after a busy interval shows the elapsed motion. A late sample cannot wind a painted frame backward.

Both mounts accept `spring`, `profiles`, `zoom` and `dispersion`. The default spring uses a 245 ms duration, 0.18 bounce and 82 ms minimum lift. Set `spring.followDuration` to 0 for direct tracking. Reduce Motion skips lift and travel. A raised picker follows a drag with a 190 ms spring. Stretch builds during the first `spring.duration` of movement, then follows sustained speed. The lens widens in quarter-pixel steps up to 8 CSS pixels while its center moves continuously. Its hit targets stay fixed. An explicit `spring.duration` also controls following unless you set `spring.followDuration`. The picker defaults to `zoom: 1.025` and carries label emphasis with the raised lens. With the default clear finish, the lens compresses the image slightly across its face and bends it back at the rim. `zoom` adjusts this refraction. Set `dispersion: 0` to remove colour separation at the rim.

The switch defaults to `zoom: 1`. Increase it to enlarge the track beneath the thumb. During a drag, the rail starts changing colour when the thumb crosses the centre, even if it crosses back before the next paint. Keyboard activation starts the change immediately. Set `spring.onDuration` and `spring.offDuration` in milliseconds to tune each direction. They default to 1.9 and 1.2 times the spring duration respectively.

When the browser supplies `getCoalescedEvents()`, the switch and segmented picker follow the intermediate touch positions. The tab dock uses the same history for its release speed. Stretch ages from the last movement, so a late packet containing a stationary hold cannot replay the flick. A quick reversal still counts as a drag. Selection commits only on release. Browsers without this API use the delivered pointer position.

The [touch replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/touch.json) checks switching from touch to keyboard and mouse, rollback and scrolling. Touch-opened menus use larger rows even when the browser sends a mouse click after the tap.

The [42-step recording](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/preferences.json) compares values and availability with [macOS AX](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/preferences-availability/mac/observations.json). Three desktop shortcuts focus the corresponding browser controls directly. Four window-wrap steps first check that Tab exits the form, then the test focuses the opposite endpoint. Browser focus at page load is outside the form. The test also changes the switch, repeat count and volume. Chromium used WebGPU. Firefox and WebKit exercised the forced opaque fallback. The replay checks DOM state and role queries. It does not measure speech or physical input.

## Add a touch slider

Keep a native `<input type="range">` and its label, step, focus and keyboard behavior. Import `mountTouchSlider` from `@cloakyard/glassloom/slider` and call `const slider = mountTouchSlider(input)`. This vertical fader puts the maximum at the top.

```html
<label for="mix">Mix</label>
<input id="mix" type="range" min="0" max="1" step="0.01" value="0.5">
<style>
  #mix { writing-mode: vertical-lr; direction: rtl; width: 44px; height: 12rem; }
</style>
```

Use `direction: ltr` to put the minimum at the top. A horizontal slider follows the text direction. You can switch `writing-mode` on the mounted input. The controller updates the drag axis and leaves pinch gestures to the browser. A swipe across the track starting on the thumb keeps the page still without seeking. A swipe starting on the bare track can scroll the panel until the same hold delay as the switch and picker. A crosswise drag rolls back any press preview without a `change`. For a custom thumb, pass `{inset: 8}` as the second argument. This distance from the input edge to the thumb center at either limit defaults to eight CSS pixels. If a parent uses `transform: scale(...)`, pass the unscaled inset and grip radius. The controller measures the scale when the drag begins.

For paired fields, use `onBegin(pointerType)` to save the draft after the slider takes focus and `onCancel` to restore it after rollback. With `mountTouchSlider`, pass `onReturn()` to handle a completed drag back to its starting value separately. It defaults to `onCancel`. A return discards the preview without a change event. The media slider lets its glass settle on a return and clears the lens immediately on cancellation. Use `onEnd()` to release visual feedback when the slider loses ownership, including taps with no value change. If that callback switches documents or tracks, call `slider.setValue(next)` even when the numeric value stays the same. This prevents the old gesture from committing or rolling back the replacement.

For a media timeline, pass `previewOnPress: true` to preview a bare-track press immediately. Update the time label on `input` and seek the decoder on `change`. The default waits for finger travel or release. Set `gripRadius` in CSS pixels to make the thumb easier to catch without changing the track limits. It defaults to `inset`.

When a player loads a new track inside `onEnd`, call `slider.setValue(next)` even if its position and duration are unchanged. This identifies the replacement so a pending key or rollback cannot seek the new track. Use `slider.refresh()` to repaint the media thumb after an external change. See the [handoff tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-web/README.md).

For the same finger tracking as a continuous media timeline, set `step="any"` and pass `{touchThreshold: "auto", touchGripRadius: 28.5}` to `mountTouchSlider`. The plain slider defaults to direct tracking. Keyboard and pen input keep their existing handling.

For a setting that should change only when a finger starts on the thumb, use `mountTouchSlider(input, {thumbOnly: true})`. For the glass timeline use `mountMediaSlider(input, {touch: {thumbOnly: true}})`. A finger that starts outside `gripRadius` can cross the thumb without grabbing it. Mouse, pen and keyboard behavior stays the same.

| During an edit | What your app receives |
| --- | --- |
| Drag with a finger or pen | `input` for each new stepped value. The thumb keeps its grip point. A stationary tap on the thumb leaves the value alone. |
| Release at a changed value | One `change`. A range key can finish a valid drag from the preview, even at a limit. |
| The panel moves under the pointer | The next pointer sample or range key discards the preview. Arrow keys step from the restored value. The old release has no effect. |
| Call `slider.cancel()`, press Escape or lose focus or capture | An `input` restoring the starting value if the preview changed. No `change`. |
| Call `slider.setValue(number)` | The native range applies its step and limits. Tracking ends silently, even when the supplied value matches the preview. |
| Reset the form | The browser restores the default. A late release cannot overwrite it. |
| Call `slider.destroy()` | The controller rolls back a pending preview, restores the original touch action and ignores later `setValue` calls. |

A second finger, window resize, track resize or axis change cancels a drag. Setting `hidden`, `inert` or `aria-disabled="true"` on a containing panel interrupts the edit, even if the panel returns before the next paint. Removing and reinserting the field or its panel also cancels it, even at identical bounds. If a focus handler redirects the press to another control, the slider never starts tracking. An app-supplied replacement takes precedence over rollback. Call `slider.destroy()` when retiring the control.

A pen tip can take over from a finger. The unfinished finger edit rolls back first. A late finger release or a finger resting on the same control leaves the pen in control. Press the barrel button to cancel the stroke. Ordinary mouse input and each browser’s arrow keys stay native.

### Magnify a media timeline

Give a native horizontal range its own wrapper and load `layout.css`. Import `mountMediaSlider` from `@cloakyard/glassloom`. It mounts the touch controller, so use it once per field. The thumb and fill follow the range’s computed direction. After changing CSS direction while idle, call `timeline.refresh()` to update the rail immediately. If the range is inside a shadow root, [mount it there](#reset-a-form-in-a-shadow-root).

```html
<div><input id="seek" type="range" aria-label="Playback position"
  min="0" max="180" step="any" value="0"></div>
```

```js
const field = document.querySelector("#seek");
let surface;
const timeline = mountMediaSlider(field, {invalidate: () => surface?.invalidate()});
// Include ...timeline.layers after the player panel in mountSurface's layers.
field.addEventListener("change", () => { audio.currentTime = field.valueAsNumber; });
```

The thumb expands on contact and stays aligned with the track through reversals. The two optional surface layers refract the fill under the thumb. Without a surface the same range and CSS thumb still work. Use `dir="rtl"` to mirror the timeline.

Set `color` on the wrapper for the elapsed portion. Use `--gl-media-track` for the remaining rail and `--gl-media-thumb` for the resting cap on a touchscreen (white by default). The live rail uses the same resolved colours as the CSS fallback. For example, a player that follows system appearance can use this style.

```css
.timeline {
  color-scheme: light dark;
  color: light-dark(#0088ff, #0091ff);
  --gl-media-track: light-dark(#00000019, #ffffff19);
}
```

These colors reproduce the [measured SwiftUI slider rail](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/0.3/limits/README.md) on a white or black background. The remaining rail is translucent, so its color changes over a photograph. To see the same endpoint geometry, use a 280 px wide wrapper and an input with `min="0" max="1" step="0.25"` on a touchscreen.

Use `spring: {minimumLift: 90, releaseDuration: 280, releaseBounce: 0.12}` to sustain a short tap for 90 ms and tune the return. The default minimum is 72 ms. On touch, the solid cap compresses slightly once after the glass clears. Re-gripping keeps its current size and velocity. With the default precise seeking, the value commits once at lift while the cap settles.

Set `max` to the track duration after loading metadata. Pause playback updates to the slider between `onBegin` and `onEnd`. Outside that interval use `timeline.setValue(seconds)` for playback updates. Call `timeline.refresh()` after changing range bounds, and `timeline.destroy()` when unmounting. The [Orbit player](../../site/orbit/player.mjs) shows rollback and track changes.

At mount, a coarse pointer such as a touchscreen selects a 37 × 24 px resting thumb. Other devices use 24 × 16 px. Override `width` and `height` to set the resting size explicitly. Touch lifts to 57 × 37 px with `zoom: 1.08`. The clear lens reflects the local rail colour along its upper rim. A mouse lifts to 44 × 28 px on a touch device or 30 × 24 px elsewhere. Use `touch` and `pointer` to customise the raised shapes, for example `touch: {width: 60, height: 38, zoom: 1.2}`. Pass a `GlassProfiles` instance as `touch.profiles` to override the touch lens finish independently of pointer input.

Pulling a finger past either stop stretches the rail and thumb together. The value stays at the limit and the hit area stays fixed. `touch.endTravel` caps this extra travel in CSS pixels (6 by default, 0 disables it). `touch.endCompression` sets the maximum fraction of rail thickness lost during that pull (default 0.36, from 0 up to but excluding 1). Reduce Motion disables the elastic pull.

Set `touch.trackExpansion` or `pointer.trackExpansion` to add that many CSS pixels at full lift without changing the hit area. Both default to 0. Edge dispersion defaults to 0.2 CSS px for touch and 0.1 for a pointer.

Press and mouse or pen release use a 235 ms spring with 0.24 bounce. Touch release uses 450 ms and 0.30 bounce. Explicit `spring.duration` and `spring.bounce` values apply to both phases unless you override them with `releaseDuration` or `releaseBounce`. Set `spring.releaseBounce` to `0` for a return without rebound. `spring.velocityWindow` smooths drag speed over 40 ms. Set it to `0` to disable speed-based stretch while keeping the thumb lift and elastic end stops. Reduce Motion keeps the thumb solid at its resting size while it follows the playhead. Turning it on during a drag also clears the raised lens and rail stretch.

For continuous scrubbing (`step="any"`), a finger can catch the thumb anywhere within its lifted width. The default grip radius is half the wider of its resting and lifted widths, with a minimum of 22 CSS pixels. Override `gripRadius` to change that area.

`touch.dragThreshold` sets how far the finger can move while lifting the lens before the value changes.

| Setting | Finger travel |
| --- | --- |
| `"auto"` (default) | 10 CSS px on compact screens. In viewports at least 700 px wide and taller than 560 px, pickup normally uses 12 px. After crossing 10 px, the next outward sample sets pickup up to 21 px. If it already covers twice the crossing distance, pickup is capped at 15 px. A first crossing of 12–15 px requires an earlier sample on that side. Jumping beyond 15 px skips the adjustment. |
| `"delivered"` | On a tablet, use the delivered crossing as the start of travel when the next packet contains several outward moves. If the crossing itself was inside a packet, pickup can instead include one more outward move, up to the size of the last step in that packet. A reversal, larger jump, lift or another group of moves ends this allowance. Compact screens keep the 10 px threshold. |
| Positive number | A fixed distance in CSS pixels. Near an end, the slider reserves at least half the remaining distance for reaching the limit. |
| `0` | Direct tracking along the visible thumb span. |

After pickup, travel uses the full rail width. With a 10 px threshold, a 116 px drag along a 252 px rail advances by 106/252 of the range. After moving twice the threshold, the thumb eases through the starting position on reversal. A bare-rail press seeks to the contact unless `touch.thumbOnly` is set. Pen, mouse and numeric steps keep direct tracking. Intermediate touch samples can stretch the continuous thumb without sending extra `input` events.

### Let a slider coast after lift

Keep the default for frame-accurate seeking. For a continuous range that should carry a fast finger drag past lift, set `step="any"` and opt in at mount.

```js
const scrubber = mountMediaSlider(field, {
  touch: {momentum: true},
  invalidate: () => surface?.invalidate(),
});
```

The lens starts closing at lift. The native range keeps sending `input` as its value moves. Use those events for the time label and `change` for the single seek at rest. Keep playback updates paused until `onEnd`. Catching the moving thumb commits its visible value before a new edit begins. Escape or `scrubber.cancel()` rolls the edit back. Calling `scrubber.setValue(seconds)` replaces it silently.

With `true`, speed is smoothed across samples, including coalesced contacts. This keeps the landing stable when a browser batches moves differently. To follow the release observed in SwiftUI touch recordings, use `touch: {momentum: {sampling: "delivered"}}`. This mode measures the last two moving intervals between delivered events. A short slowdown before lift has less influence. It drops the earlier speed on reversal. Batching can change the landing in this mode. Both modes use intermediate contacts for the lens.

Choose pickup and release independently. To follow the iOS and iPadOS 27.3 touch recordings for both phases, set `touch: {dragThreshold: "delivered", momentum: {sampling: "delivered"}}`. On `mountTouchSlider`, the corresponding options are `touchThreshold` and `touchMomentum`.

On a tablet, the same finger path can produce different results depending on which moves the browser delivers together. For example, suppose the finger has moved 9.5 px, followed by samples at 15, 21 and 27 px. The table shows how far the value advances along the rail by the last sample.

| Browser delivery | Automatic pickup | Delivered pickup |
| --- | ---: | ---: |
| Three separate moves | 6 px | 6 px |
| 15 px, then 21 and 27 px together | 6 px | 12 px |
| 15 and 21 px together, then 27 px | 6 px | 0 px |

During a fast tablet drag, delivered pickup can follow two consecutive outward moves beyond the usual 15 and 21 px limits. Each move must cover at most 10 px. An isolated jump still starts travel. The [return-stroke replay](../../site/scripts/replay-slider-returns.mjs) uses `touch: {thumbOnly: true, dragThreshold: "delivered", momentum: {sampling: "delivered"}}`. Run `node site/scripts/replay-slider-returns.mjs` from the repository root. It compares settled values after seven consecutive contacts per appearance on [iPhone and iPad simulator recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/slider-returns-0.3/README.md). The labels show where the slider settled. They cannot identify the exact point of pickup or establish physical touch latency.

A slow release moves slightly and returns to the lift value. A fast release keeps the last moving speed, even after holding still. By default, a release delayed by at least one `duration` commits the lift position immediately. When the release is older than the thumb’s release duration, the lens clears without replaying its animation. To tune momentum, replace `true` with an object. Numeric options are nonnegative.

| Option | Default | Effect |
| --- | ---: | --- |
| `minSpeed` | 100 | Minimum speed in CSS px/s for a different landing value |
| `projection` | 99 | Milliseconds of travel at release speed. Zero keeps the lift value as the target. |
| `maxTravel` | 48 | Maximum travel in CSS px, bounded by the rail ends |
| `sampling` | `"smoothed"` | Use `"delivered"` for the two most recent moving intervals |
| `lastWeight` | 0.2 | Weight of the newest interval from 0 to 1 in delivered mode. The previous interval gets the rest. |
| `lateInput` | `"precise"` | With delivered sampling, choose `"settle"` to skip expired presses and recover a delayed final movement. |
| `liftWindow` | 1 | In delivered mode, subtract the last move’s value travel from the projection if the finger lifts within this many milliseconds. The finger may have moved farther than the value during pickup or reversal. Set to 0 to require identical timestamps. |
| `velocityWindow` | 32 | Milliseconds of smoothing in smoothed mode |
| `duration` | 450 | Milliseconds until the release commits |
| `launch` | 1 smoothed, 0.25 delivered | Fraction of finger speed carried into a fast throw, from 0 to 1 |
| `response` | Full duration for smoothed input, 350 ms for delivered input | Fast spring response in milliseconds, greater than zero and no longer than `duration`. If you change `duration` from 450 ms, the delivered response defaults to 80% of the new duration. |

Use `launch` and `response` to change how a fast drag settles without changing its destination or commit time. For example, `{sampling: "delivered", duration: 300}` uses a 240 ms fast response. An explicit `response` overrides that choice. Slow returns use the full duration and retain 90% of release speed in delivered mode or all of it in smoothed mode. The speed threshold uses the original measured speed.

The [slider replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-response/README.md) matched Rust within 0.001 pt at every sampled phase in three browsers. All 32 recorded drags per browser landed within 0.5 pt of SwiftUI using delivered pickup and momentum. During quick throws the 350 ms response followed binding writes more closely but increased mean error against display callbacks. The replay cannot measure physical touch latency.

Zero `duration`, `velocityWindow` or `maxTravel` disables coasting. Reduce Motion, a zero-duration media spring, bare-track presses, direct tracking, fixed steps, mouse, pen and keyboard keep precise seeking. For a plain range use `mountTouchSlider(field, {touchThreshold: "auto", touchMomentum: true})`. The same settings object works in place of `true`.

### Recover delayed touch input

For a timeline that should coast even when the main thread stalls, opt in on a continuous range.

```js
const scrubber = mountMediaSlider(field, {
  touch: {
    dragThreshold: "delivered",
    momentum: {sampling: "delivered", lateInput: "settle"},
  },
  invalidate: () => surface?.invalidate(),
});
```

If the initial press is already one `duration` late, the control ignores it. During a drag it skips expired previews. When the final move and lift both arrive late with timestamps within `liftWindow`, a fast drag can commit the projected position immediately. The control uses the same distance calculation as a live release. It subtracts the last move's change in value before applying `maxTravel` to the remaining throw. This keeps a quick reversal moving in the intended direction even with a short travel limit.

A drag that returns to the initial grip restores the starting value without committing a seek. Fresh movement resumes tracking. Cancellation or a replacement value still takes precedence. Keep the default `lateInput: "precise"` to stop at the lift position after a stall.

## Search a collection

Try [Place search](../../site/src/pages/showcase/search.astro) at `/showcase/search/`. The field and the suggestion list share one surface with a standard material and a refracting lens. Supply the markup so prompts, scope names, empty messages and recovery actions can use your app’s language.

```html
<section id="places">
  <input type="text" role="combobox" inputmode="search" autocomplete="off" aria-label="Find places">
  <div data-scopes role="radiogroup" aria-label="Scope" hidden>
    <label><input type="radio" name="places-scope" checked>All</label>
    <label><input type="radio" name="places-scope">Water</label>
  </div>
  <div id="places-list" role="listbox" aria-label="Suggestions" class="gl-suggestions" hidden></div>
  <p role="status"></p>
  <div data-unavailable class="gl-unavailable" hidden>
    <h3>No results for “<bdi data-query></bdi>”</h3>
    <button type="button" data-clear>Clear search</button>
  </div>
</section>
```

```js
import {mountSearch} from "@cloakyard/glassloom";

const root = document.querySelector("#places");
const places = [{id: "1", name: "Lake", water: true}, {id: "2", name: "Larch", water: false}];
const search = mountSearch(root, {
  matches(query, scope) {
    const term = query.toLowerCase();
    return places.filter(place => (!scope || place.water) && place.name.toLowerCase().includes(term));
  },
  onChange({results}) {
    root.querySelector("[role=status]").textContent = results.length + " matches";
  },
  onSubmit({item, query}) { console.log(item?.id, query); },
});
```

Give each instance its own list ID and radio group name. Only the text input and listbox are required. The synchronous provider returns all matching records in order. A nonempty query offers at most eight completions. `onHighlight(item)` provides a preview and receives `null` when selection clears. Enter sends the typed query or the highlighted record to `onSubmit` once. Tab to the radio group and use the arrow keys to change scope. Browsers can reserve Control + Page Up and Page Down for changing tabs.

Call `search.refresh()` when records change. This invalidates old options, including activations queued before a replacement. Arrow keys skip hidden and disabled suggestions. If the highlighted record disappears or becomes unavailable, Return dismisses the suggestions and preserves the typed query. [Selection follows the displayed record](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-handoff/README.md) when options change order.

`search.clear()` and any `data-clear` button keep the current scope and return focus to Search unless the callback transfers focus to another editor or destroys the control. Use `search.destroy()` before removing the view. Marked text stays in the browser editor while the result view retains the last committed query.

The [browser replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/search.json) compares query, scope, result count and presentation across 19 states with SwiftUI and Linux. SwiftUI recorded two submit notifications on completion. Glassloom sends one. The 43 toolbar states check editing, selection through resize, scrolling and activation against Linux X11. Six toolbar menu and traversal steps are outside this standalone control. DOM clicks test handler behavior. A separate touch replay taps the Water label and Lagoon at 390 CSS pixels and 2×. Clearing and restoring from an empty search preserves Water. This uses emulated touch with opaque surfaces. A physical touchscreen and an on-screen keyboard still need testing.

The [Pinyin replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/search-ime.json) uses real candidate windows in Firefox and Chromium.

## Navigate the library

[Place Library](library.mjs) keeps the selected option separate from the target of an open row menu. Select Larch, then hold or right-click Lagoon. The review alert names Lagoon. Cancelling restores list focus with Larch selected. The removal dialog opens with its title focused. Return leaves it open until the user focuses or clicks a button. Removing the selected place clears the detail. Down then selects the first remaining result.

The [browser replay](../../site/scripts/test-library.mjs) compares 13 navigation states with [SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library/results.json) and 16 action states with [SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/results.json) and [Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-actions/windows/light/results.json). It checks selection, visible counts, navigation availability, dialog labels and list focus after dismissal. A second browser tab stands in for a second desktop window. Search uses the browser field directly, leaving Find and zoom shortcuts available. Shift+F10 follows Windows and Linux. The recorded Mac outline kept focus without opening that menu.

The [results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/library.json) cover light at 1.5× and dark at 2×. The replay checks logical states. Narrow screens stack the panes. At 375 px, touch emulation checks Next, Previous, a hold on Pine while Lagoon is selected, cancellation of the removal prompt and edits in Settings. Chromium delivers the hold through its touchscreen protocol. Firefox and WebKit use Pointer Events for the hold. A cancelled strength drag restores 50%. A tap sets 100% and reopening Settings checks the value, preview switch and label size. At 320 px with text enlarged to 32 px, accepting the review and removing Lagoon produces one review and one removal. The menu follows its anchor through scrolling, including a delayed scroll event after a tap in Firefox. Opening the menu focuses the first command. On Linux Firefox fires a second context menu event on that command. Handling it inside the menu keeps Enter available for the review alert.

## Share Library Settings across tabs

Open **Settings** with the button or use Control+comma or Command+comma with focus in the Library if the browser passes the shortcut through. Edit Profile, hide the previews, change the label size and drag Glass strength. The toolbar uses the same surface host as the other Web examples. During a strength drag or label size preview, the first Escape cancels that edit. Press Escape again or choose Done to close Settings. Opening from search returns focus to the results list so the next key leaves the filter intact.

Give each Settings button in the Library the `data-open-settings` attribute before mounting. The dialog returns focus to the button that opened it. If the toolbar removes that button during an edit, the results list receives focus unless the app has already moved focus elsewhere.

The [controller](library-settings.mjs) takes a Library root and an optional channel name and change listener. Use the [showcase markup](../../site/src/pages/showcase/library.astro) for the labelled dialog and segmented picker. Both Library controllers ship as opt-in modules. Import the modules your page needs.

```js
import {mountLibrary} from "@cloakyard/glassloom/library";
import {mountLibrarySettings} from "@cloakyard/glassloom/library-settings";

const library = mountLibrary(root);
const settings = mountLibrarySettings(root, {
  channelName: "places:settings:v1",
  onChange(value) {
    strength = value.strength / 100;
    surface.invalidate();
  },
});
// Call settings.destroy() and library.destroy() when removing the Library.
```

The glass responds locally as the thumb moves. Other tabs receive the strength only on commit. If a newer strength arrives during a pen or touch drag, that edit wins. For Profile, other tabs see the committed text after composition. Cancelling an input method edit restores any profile received in the meantime.

A named BroadcastChannel exchanges edits with open tabs in the same origin and storage partition. Each field tracks its own version. New tabs ask for the latest values. The profile, preview visibility, label size and strength stay in memory. Queries, selection and removals are local to each tab. Omit the channel name for an independent view. When messaging is unavailable the local controls still work. Other scripts on the same origin can join the channel. Keep sensitive data out of it.

The replay compares the profile and summary at [13 SwiftUI checkpoints](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings/results.json). Each browser tab owns one modal dialog. SwiftUI opens a separate Settings window. The test counts each open dialog alongside its tab and checks focus, keyboard routing, live edits and a second tab receiving updates in both directions. The browser keeps its own Find and zoom shortcuts.

## Navigate a journal in one, two or three columns

Try [Waypoints](../../site/src/pages/showcase/waypoints.astro) at `/showcase/waypoints/`. Load the package stylesheet and give the view a bounded width and height. Use two direct children for sidebar and detail, or insert a content list between them. The [controller](navigation-columns.mjs) leaves children mounted so their selections and drafts survive collapse.

```html
<div id="journals">
  <nav data-gl-column="sidebar"><button data-gl-show="content">Coast</button></nav>
  <section data-gl-column="content"><button data-gl-show="detail">Low tide</button></section>
  <section data-gl-column="detail">
    <button data-gl-show="content">Back</button>
    <textarea data-gl-initial aria-label="Field note"></textarea>
  </section>
</div>
```

```js
const view = mountNavigationColumns(document.querySelector("#journals"), {
  sidebarWidth: 182, contentWidth: 240, preferred: "sidebar",
  sidebarMin: 160, contentMin: 212, detailMin: 240,
  sidebarLabel: "Resize journals", contentLabel: "Resize pages",
  onChange(state, resize) {
    save(state);
    // Optional status element with role="status" and aria-live="polite".
    if (resize) {
      const label = resize.column === "sidebar" ? "Journals" : "Pages";
      const status = document.querySelector("#pane-size");
      if (status) status.textContent = label + " width " + resize.paneWidth + " pixels";
    }
  }
});
```

Keep the selection in your app. Update it in a button handler before the delegated navigation action runs. Use `view.show("sidebar")`, `view.show("content")` or `view.show("detail")` for external shortcuts. Provide a way back from each compact destination. Move `data-gl-focus-target` to the selected row when your selection changes. This target takes priority over the last focused control. Missing, hidden or disabled targets fall back to the last usable control, a visible `data-gl-initial` target or the pane itself. The preferred pair shows sidebar and content when navigating back to the sidebar and content and detail otherwise.

Read `view.columns` for visible destinations and `view.value` for committed widths, preferred destination and visibility. Restore a snapshot or part of it silently with `view.update(...)`. Visibility accepts `"all"`, `"doubleColumn"` or `"detailOnly"`. Each stored width includes the one-pixel divider. The separator’s accessible minimum, maximum and current value refer to the pane alone. For example, a saved sidebar width of 182 gives the pane 181 CSS pixels.

On a committed resize, the optional second argument to `onChange` identifies the `column` and its `paneWidth` excluding the rule. Navigation calls `onChange` without that argument. Drag previews, cancelled drags, keys blocked at a limit and host updates do not invoke the resize callback. Temporary limits and interrupted drags leave saved widths alone. A new host update ends a drag, including when it matches the preview. The direction follows the element's `dir`. Use `view.destroy()` to remove dividers and restore the original panel attributes.

The [example storage helper](../../site/src/pane-preferences.ts) saves only dimension fields and a format version. On HTTP or HTTPS, select **Remember widths** in Waypoints or **Remember inspector width** in Scroll bars to keep later edits. Clear the checkbox to remove those preferences. Split workspace saves both axes when you choose **Remember sizes**. **Forget sizes** removes the snapshot without resizing the current panes. Downloaded files keep sizes in the page. Storage failures leave the controls usable.

To repeat the [reload checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/pane-persistence.json), serve the built site on loopback. From `site`, run `SITE_URL=http://127.0.0.1:4321 node scripts/test-pane-persistence.mjs`. The test opens a second tab to check stale writes and exercises invalid, newer and full storage.

The [Waypoints replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/waypoints-access.json) checks the measured pane against the separator’s numeric range and the status message. When a destination changes on the same keypress as focus, a reader may reuse its previous landmark name. Give each region a stable name such as Pages or Note. Use a heading inside it for the selected journal or page.

## Keep navigation state across tabs and history

[Photo navigation](../../site/src/pages/showcase/navigation.astro) at `/showcase/navigation/` uses three independent [controllers](navigation.mjs). The tab strip, path buttons, sidebar and disclosure button use the same glass surface and shader. The HTML remains interactive in opaque mode. Mount each controller only once on a stable group of controls.

```js
const tabs = mountTabs(root.querySelector('[role="tablist"]'), changed);
const stack = mountNavigationStack(root.querySelector("#stack"), changed);
const split = mountSplitView(root.querySelector("#split"), {compactBelow: 520, onChange: changed});

function changed() {
  const photos = {tab: tabs.value, stack: stack.value, split: split.value};
  history.pushState({...history.state, photos}, "");
  surface.invalidate();
}
```

The application decides whether to use browser history. The example saves the initial entry with `replaceState` and reads the current entry on reload and `popstate`. Call each controller's `update(value)` to restore its own snapshot without firing another change callback. Call `destroy()` before replacing the controls. The example keeps destinations in session history. It does not support sharing a URL to a photo or restoring a path across browser profiles.

- **Tabs** use buttons with stable IDs and `role="tab"`. Each `aria-controls` points to a different labelled tab panel. Arrow keys follow the writing direction and orientation. Home and End select the first or last enabled tab. Selecting the active tab leaves history untouched.
- **Stack** pages use unique `data-route` values. The first page is the root. Buttons with `data-destination` push a route. Back pops one route, Home saves the path and clears it, and Restore replaces the path. The snapshot contains `path` and `saved` arrays. Add `tabindex="-1"` on pages that can receive focus when there is no enabled destination or Back button.
- **Split view** buttons in `data-sidebar` pair each `data-folder` with a `data-detail` of the same name. The `data-toggle-sidebar` button reports the current visibility through `aria-expanded`. The snapshot stores `folder` and the wide layout's `collapsed` preference. Below the width threshold in CSS pixels, choosing a folder hides the sidebar. Widening the container restores the previous wide layout.

The [replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/navigation.json) checks the [17 desktop states and 12 changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/navigation/results.json) plus 13 keyboard states in each appearance. The 176-pixel sidebar allocation shifts the centered heading by 88 CSS pixels. SwiftUI keeps focus on Back as it becomes disabled. The Web example moves focus to Open album, then View photo when the album reopens. The replay also checks browser Back and Forward, reload, right-to-left traversal, compact selection and enlarged text. These are behavior and geometry comparisons. Animation and optical parity remain open.

## Check Linux input and announcements

The [toolbar replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/toolbar-access.json) follows Share into More, opens Organize, skips disabled Copy and activates Share. Widening the toolbar returns focus to Share. In all three browsers, Orca announced the full width as 640 pixels and 100 percent, then 639 pixels after Left Arrow.

Keep the opener’s `aria-controls` link to its dialog. Without it, WebKitGTK crashed on return to More with Orca active. WebKitGTK can announce More as a combo box. In Chromium, Orca can omit the first name after changing levels, so the replay also checks focus through AT-SPI.

The [search replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/search-access.json) uses a private display and reader for each browser. Chromium and Firefox produced the expected speech in 19 checked intervals each. WebKitGTK produced 15, including the empty result, the restored count and the scope on return to the field. Four radio focus and selection checks use AT-SPI directly. Orca did not consistently speak the WebKitGTK radios themselves or the accepted name. The generated speech can repeat a count when the editor regains focus.

The [folder replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/folder-access.json) runs 19 actions per browser in Orca sticky focus mode. Chromium and Firefox announce the expanded or collapsed state. WebKitGTK speaks the updated count of visible or hidden subfolders. It can call Reset view a combo box. In all three browsers, focus returned to the opener on cancellation and confirmation. AT-SPI returned eight mask characters for eight sample letters. The sample did not appear in generated speech. This check covers one synthetic input on a private bus.

The [Orca replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/access.json) checks 15 shared actions per browser, from finding Pine to removing the last matching place. Chromium 159 and Firefox 162 use a field fill to avoid single-letter browse commands, then Down and Shift+F10. WebKitGTK 27.2 uses only the keyboard. Tab reaches search, Insert+A twice enables sticky focus mode, P filters the list and Down selects Pine. Tab passes New library tab and reaches Place actions. Space opens the menu for review and Return reopens it for removal. MiniBrowser can intercept Shift+F10.

The GTK page crashed when Orca focused the menu button containing an inline SVG. Using a text ellipsis with the same accessible name and popup semantics allowed both keyboard activations to finish. Orca still calls the GTK button a combo box. The test checks its name and both subsequent menu actions.

Enter opens the review alert, Escape restores list focus and Control+comma opens Settings. Browser zoom reached 200% in Chromium and Firefox and 207% in WebKitGTK. Reset restored the viewport, focus and selection. The replay then opens the removal dialog, tabs through Cancel to Remove and confirms. The test rejects the previous review prompt in the removal dialog and checks that the empty list announces “No matches” without offering row commands. Each dialog uses a fresh copy of the confirmation template so its accessible role and prompt describe the current action.

These runs use opaque controls on Xvfb. They measure generated speech text. Audible playback, latency and pronunciation remain untested.

The [Fcitx 5 replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/ime.json) uses the Linux toolbar's Pinyin configuration. Typing `la` finds three places. While composing `zhongguo`, the candidate window appears and the three results stay visible. Committing `中国` clears the list. Escape discards a second composition without removing the committed text. Firefox undid the commit to `la` immediately. Chromium's first undo left the text unchanged and the next returned to `l`. Both queries show three rows. Redo restored `la中国` in both engines. The page leaves undo grouping to the browser.

## Reproduce

Use the site's pinned Node tools and Playwright browsers. Run these commands from the repository root with NumPy and Pillow available.

```sh
python3 scripts/verify-web-glass.py
python3 scripts/verify-web-glass.py --capture
python3 scripts/verify-web-glass.py --webgl --capture
python3 scripts/restore-study.py --fetch 'evidence/interaction/content/text/*/swiftui/' \
  'evidence/interaction/content/photo/*/swiftui/' 'evidence/interaction/content/layers/*.png' \
  'evidence/interaction/field/*/swiftui/'
python3 scripts/verify-web-motion.py --capture
cd site
npm run restore:web
npm run test:web-consumer
npm run verify
npm run preview -- --host 127.0.0.1 --port 4321
```

In a second terminal inside `site`, run `SITE_URL=http://127.0.0.1:4321 npm run test:web -- --webgpu`. Omit `--webgpu` to force the opaque fallback on all three engines. The isolated Chromium run uses software rendering and repeats the overlap check with both WebGPU adapters withheld. The published page uses normal feature detection. To refresh evidence after a deliberate review, add `--write` to the capture, consumer and WebGPU test commands.

To repeat the Linux input runs from `site`, serve the built page on loopback and install headed Playwright browsers, Xvfb, xdotool, xprop and dbus-run-session. The speech checks need Orca and AT-SPI in English. The folder, toolbar, split, table, calendar and search checks also need Python with PyGObject and AT-SPI. The last two commands need `fcitx5-remote`, Fcitx 5 with XIM, Classic UI and Pinyin, the GTK XIM module and Python with PyGObject and AT-SPI. Set `ATSPI_PYTHON` if needed. Each run creates a private display, session bus and home directory. Override the headed executables with `GLASS_CHROMIUM` or `GLASS_WEBKIT` if needed. Add `--write` to refresh the corresponding record.

```sh
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --folders
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --toolbar
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --atlas
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --inspector
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --splits
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --waypoints
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --table
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --almanac
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --search
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --ime
SITE_URL=http://127.0.0.1:4321 node scripts/test-web-access.mjs --ime --search
```

## What the measurements show

The [24 WebGPU crops](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/glass/results.json) cover two appearances, standard and increased contrast, three backdrops, and Clear and Regular at 2×. The grader locates the native capsule independently and excludes the foreground label. The largest mean absolute RGB difference from SwiftUI was 5.402/255 inside the lens and 8.633/255 at the outer 2 pt rim. On both charts the [Clear capsule](../../docs/research.md#clear-capsule-refraction) must keep median stripe displacement below 0.25 pt at standard contrast and 0.5 pt with [Increase Contrast](../../docs/research.md#clear-and-regular-with-increase-contrast).

For each scene, the [capture check](../../scripts/verify-web-glass.py) compares both renderers with the reviewed WebGPU error against SwiftUI. It also grades the [Regular shoulders](../../docs/research.md#regular-capsule-shoulders) at both contrast settings and the Clear shoulders at increased contrast. An increase of 1/255 or more in any scored region fails that scene. Explicit calibration experiments and baseline updates run separately.

The [current Metal replay](../../docs/research.md#cross-platform-capsule-audit) stayed within 0.117/255 of WebGPU inside all 24 lenses. The 7.601/255 difference in the archived browser report uses an older Metal render. For those same dark Regular steps with Increase Contrast, the current difference is 0.008/255.

The [motion archive](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/motion/results.json) compares every visible SwiftUI step at 2×. Of 512 requested steps over text and photography in light and dark, the native recording presented 506. The browser rendered all 65 positions in both directions and returned to identical pixels. The largest mean absolute RGB differences were 7.543/255 on the face and 9.365/255 at the rim. The current face was closer to SwiftUI than a one-step delay in all four runs. The comparison measures pixels at registered positions. It cannot measure presentation latency.

For overlap the replay checks three photos, three offsets, both appearances and both shadow settings. It renders each toolbar alone and in both orders. The lowest correlation with the SwiftUI change in paint order was 0.835. Separately, twelve four-layer draws at four device scales matched full redraws byte for byte. The [browser test](../../site/scripts/test-layers.mjs) checks scrolling, swapping twice, resize, fallback and the recorded comparison.

Run `python3 scripts/verify-web-motion.py --capture` from the repository root to compare both renderers with SwiftUI and each other. Across 516 scrolling frames and 72 paint orders on SwiftShader, the largest regional mean difference between WebGL 2 and WebGPU was 0.469/255 in the overlap. The replay also checks nested clips at 1×, 1.25×, 1.5× and 2×.

SwiftShader is a software adapter. See the [M2 Max study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/README.md) for hardware results and the [iPhone and iPad replay](../../reference/web-editor/README.md) for simulator input. Mobile GPUs, arbitrary group shapes, physical touch, VoiceOver, Narrator and Rust/Wasm integration remain open.
