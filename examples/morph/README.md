# Glassloom Morph

Drag one refracting lens over River delta. Choose **Capsule**, **Circle** or **Tile** even while the shape is moving. Tap the lens to cycle through the shapes. Switch between **Clear** and **Regular** in the upper right, or use the target button to center the lens.

## Run locally

From the repository root, use Node.js and Python 3 with a new output directory.

```sh
node examples/morph/build.mjs target/morph
python3 -m http.server 44578 --bind 127.0.0.1 --directory target/morph
```

Open [the example](http://127.0.0.1:44578/). The [build script](build.mjs) copies the versioned public Web module, shader, photograph and icon into the output directory. You can copy that directory to another machine and serve it locally. No external network or package installation is required to run the app.

Focus the lens and use the arrow keys to move it. Hold Shift for one-pixel steps. Space and Return cycle the shape. Press Escape during a drag to restore the original position. Moving focus away from the lens also cancels the drag. Reduce Motion makes shape changes immediate and suppresses pickup growth. With transparency disabled or neither GPU API available, the solid preview keeps the same controls.

## How it works

[The app](morph.mjs) keeps one `createGlassMorph()` instance for the lifetime of the lens. A new target samples the previous trajectory at input time. The [Glassloom surface](../../ports/web/README.md#limit-backdrop-uploads) samples it again during paint, uses that geometry for both the hit area and the shader, then requests another frame only while the spring is active. The background stays keyed until its size changes.

A grab freezes the outline that was actually visible under the pointer. A separate scalar spring expands it by up to 8 CSS pixels per side, so catching the edge of a shrinking capsule keeps the pointer on the glass. Release resumes the shape change from the held outline.

## Repeat the check

With the local server running and the site's Playwright and Chromium installed, run the following in a second terminal. The optional final argument names an existing screenshot directory.

```sh
mkdir -p target/morph-views
node examples/morph/check.mjs http://127.0.0.1:44578/ target/morph-views
```

On macOS 27.3.1 (26C91), headed Chromium 161.0.8219.4 used the M2 Max WebGPU adapter (`apple`, `metal-3`, non-fallback). The check covered a mid-flight reversal, pickup, Escape, a late release, a fresh drag, keyboard movement, changing finish, and emulated touch at 393 × 790 with Reduce Motion. The shrinking-edge test freezes the sample clock 35 ms after a capsule starts turning into a circle. It grabs 4 CSS pixels inside the rim, drags left, checks the pointer is still over the lens, transfers focus and verifies that a late release leaves the starting position intact. Both idle intervals had zero queue submissions over 12 animation callbacks. A separate page with both GPU APIs disabled still switched to a capsule. Physical touch, screen reader feedback, displayed frame latency and agreement with SwiftUI pixels remain unverified by this study.
