# Glassloom in a browser

This experimental JavaScript port shares [glass.wgsl](../../shaders/glass.wgsl) with the desktop renderer. Try [Settings](../../site/src/pages/showcase/web.astro) at `/showcase/web/` and [Place Library](../../site/src/pages/showcase/library.astro) at `/showcase/library/`. It has no runtime package dependencies. Use a secure context such as HTTPS or localhost. The released GPUI crate targets desktop applications.

## Build a standalone app

From the repository root, choose a new output directory. The [builder](build.mjs) uses Node built-ins. The recorded build used Node 24. The output contains plain HTML, ES modules, the untouched WGSL file and the MIT license. No npm install is needed for this build.

```sh
node ports/web/build.mjs ./volume-demo
python3 -m http.server 4321 --bind 127.0.0.1 --directory ./volume-demo
```

Open [the volume slider](http://127.0.0.1:4321/). To integrate it, copy the generated `glassloom-<hash>` folder beside your application. Follow the import in the generated `app.mjs`. The [example](example/app.mjs) imports `mountSurface` and `loadShader`. The builder fills in the versioned path. Serve the directory over HTTPS or localhost with a JavaScript MIME type for `.mjs`. Keep all files together. The folder name changes when a module or shader changes. The loader resolves the shader relative to the module and checks its full SHA-256 digest using Fetch integrity.

[The host](surface.mjs) accepts separate background and output canvases, a DOM target, a drawing function and a material function. Pass `shader: loadShader` to load the file only when a GPU adapter and canvas context are available. A material supplies at least a radius in CSS pixels. Call `invalidate()` after a backdrop, position or finish change and `destroy()` when removing the view. Size and appearance changes update automatically. The host keeps the output hidden on failure. Give the foreground an opaque default fill.

### Browser support

| Recorded engine | Tested behaviour |
| --- | --- |
| Chromium 160 | WebGPU on SwiftShader, forced opaque mode, shader integrity failure and recovery after explicit device destruction in Settings. |
| Firefox 162 and WebKit 27.2 | Opaque controls with WebGPU disabled. Hardware acceleration on these engines remains unverified. |

The [consumer test](../../site/scripts/test-web-consumer.mjs) builds twice in a fresh temporary directory and compares every output byte. It serves only the generated files under a nested path. On Chromium the test adds a newline to otherwise valid WGSL. Integrity checking rejects the response, the panel stays opaque and ArrowRight still changes 50% to 51%. The three forced opaque runs issue zero shader requests. [Recorded versions and results](../../evidence/web/consumer.json)

## Draw a surface

Place a WebGPU output canvas between the backdrop and the HTML controls. Keep the controls on an opaque background until the first draw succeeds. Supply an origin-clean, opaque canvas or ImageBitmap. The renderer cannot sample arbitrary elements behind a page.

```js
import {createGlassRenderer} from "./ports/web/glass.mjs";
import shader from "./shaders/glass.wgsl?raw"; // Vite

const fallback = () => { output.hidden = true; };
let renderer;
try {
  renderer = await createGlassRenderer(output, shader, fallback);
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

Use the same CSS dimensions for both canvases. Positions and lengths are in CSS pixels relative to the source. Strength runs from Clear at 0 through Regular at 0.5 to Frosted at 1. The single active lens supports circular or continuous corners, bend, brightness, rim, highlight, halo and saturation. The renderer builds up to four smaller texture levels on the GPU and reuses them until the backdrop dimensions change. Draw again after changing the source, size or material.

The [example host](../../site/src/web-scene.ts) coalesces changes into animation frames. It preserves native controls and switches to an opaque panel on device loss, forced colors or reduced transparency. When an active device fails, the renderer releases its resources and calls the error handler with `"device-lost"` as the second argument. The host attempts one replacement per page. A second loss or failed setup leaves the form opaque.

The [Chromium recovery check](../../site/scripts/test-web.mjs) destroys the first SwiftShader device and holds the replacement while a keyboard edit changes the volume. The edit and focus survive the next draw. The next six idle animation frames submit no GPU work. After the second loss, the same slider accepts another edit on the opaque panel. This exercises explicit device destruction. Physical adapter resets and driver failures remain open.

## Navigate Settings

[The picker](picker.mjs) uses one tab stop. Its owner provides the selected index, updates disabled indices and accepts selection changes. Arrows preview, Space commits and Escape cancels. The host keeps a disabled selection visible. [Preferences](preferences.mjs) coordinates the switch, number input, sound picker and volume range. Tab can leave the form.

The [42-step recording](../../evidence/web/preferences.json) compares values and availability with [macOS AX](../../evidence/interaction/preferences-availability/mac/observations.json). Three desktop shortcuts focus the corresponding browser controls directly. Four window-wrap steps first check that Tab exits the form, then the test focuses the opposite endpoint. Browser focus at page load is outside the form. The test also changes the switch, repeat count and volume. Chromium used WebGPU. Firefox and WebKit exercised the forced opaque fallback. The replay checks DOM state and role queries. It does not measure speech or physical input.

## Navigate the library

[Place Library](library.mjs) keeps the selected option separate from the target of an open row menu. Try selecting Larch and right-clicking Lagoon. The review alert names Lagoon. Cancelling restores list focus with Larch selected. The removal dialog opens with its title focused. Return leaves it open until the user focuses or clicks a button. Removing the selected place clears the detail. Down then selects the first remaining result.

The [browser replay](../../site/scripts/test-library.mjs) compares 13 navigation states with [SwiftUI](../../evidence/interaction/library/results.json) and 16 action states with [SwiftUI](../../evidence/interaction/library-actions/results.json) and [Windows](../../evidence/interaction/library-actions/windows/light/results.json). It checks selection, visible counts, navigation availability, dialog labels and list focus after dismissal. A second browser tab stands in for a second desktop window. Search uses the browser field directly, leaving Find and zoom shortcuts available. Shift+F10 follows Windows and Linux. The recorded Mac outline kept focus without opening that menu.

The [results](../../evidence/web/library.json) cover light at 1.5× and dark at 2×. Both runs compare logical states. Narrow screens stack the panes. Touch taps are emulated, composition events are synthetic and the 320 px check enlarges text to 32 px. The menu follows its anchor through scrolling, including a delayed scroll event after a tap in Firefox. Screen reader announcements, physical input, actual IMEs and window restoration across restarts remain open.

## Reproduce

Use the site's pinned Node tools and Playwright browsers. Run these commands from the repository root with NumPy and Pillow available.

```sh
python3 scripts/verify-web-glass.py
python3 scripts/verify-web-glass.py --capture
cd site
npm run test:web-consumer
npm run verify
npm run preview -- --host 127.0.0.1 --port 4321
```

In a second terminal inside `site`, run `SITE_URL=http://127.0.0.1:4321 npm run test:web -- --webgpu`. Omit `--webgpu` to force the opaque fallback on all three engines. Only the isolated Chromium comparison uses test flags to request software WebGPU. The published page uses normal feature detection. To refresh evidence after a deliberate review, add `--write` to the capture, consumer and WebGPU test commands.

## What the measurements show

The [24 browser crops](../../evidence/web/glass/results.json) cover two appearances, standard and increased contrast, three backdrops, and Clear and Regular at 2×. The grader locates the native capsule independently and excludes the foreground label from the interior mask. It measures the outer two points separately. The largest mean absolute RGB difference from SwiftUI was 5.402/255 inside the lens and 16.202/255 at the rim.

The 12 standard frames stayed below the 4/255 Metal interior limit. For increased contrast, only the corrected Metal tonal steps are archived. Dark Regular differed from those older Metal steps by 7.600/255 and from SwiftUI by 0.985/255. The [later WGSL contrast fit](../../docs/research.md#linux-desktop-contrast) targets SwiftUI. The report keeps the Metal mismatch visible. SwiftShader is a software adapter. Hardware performance and recovery, moving content, additional shapes, screen readers and Rust/Wasm integration remain open.
