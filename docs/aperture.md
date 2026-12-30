# Aperture

Aperture puts a movable Glassloom lens over three scenes. Start on **Whitewater** and drag the clear circle across the diagonal line of surf. Hold the lens still and switch to **Regular**, then **Frosted**. Watch how much of the foam stays sharp at the center and where the wave bends at the rim.

The [native app](../crates/glassloom/examples/aperture.rs) uses the same Rust source on macOS, Windows and Linux. The [browser app](../site/src/aperture/app.mjs) uses Glassloom’s Web renderer and the same artwork. Use the browser version for phones and tablets.

## Open the browser app

If you already have `Aperture.html`, open it in a browser with JavaScript enabled. The file contains the scenes, controls and shaders. If a mobile file viewer only previews the HTML, open the site version in a browser.

To build the offline file, use a full checkout of `dev` at version **0.3.0-dev.1**. Run the following commands from the repository root with the [project’s Node version](../site/.node-version) and npm.

```sh
npm --prefix site ci
npm --prefix site run build:aperture
```

Open `target/Aperture.html`. You can copy just this file to another computer. To build and preview the [site page](../site/src/pages/showcase/aperture.astro) with the same dependencies, run the following commands.

```sh
npm --prefix site run build
npm --prefix site run preview -- --host 127.0.0.1
```

Open `/showcase/aperture/` at the address printed by Astro. **Lens settings** shows the active renderer. The Web app attempts WebGPU, then WebGL 2 and finally opaque controls. Append `?renderer=webgl` to the page URL to skip WebGPU or `?renderer=opaque` to test the solid fallback. When the browser offers **Retry**, use it to attempt recovery.

### Play ocean footage in the browser

Use a short H.264 MP4 that you have permission to include. Run the following command from the checkout root to embed the clip in a separate, self-contained file. The file grows by about 1.33 times the size of the clip. Strip audio before building if you want to omit it from the file.

```sh
node site/scripts/build-aperture.mjs --surf ocean.mp4 --output target/Waves.html
```

Open `target/Waves.html`. Whitewater plays the muted clip under the glass, even when the lens is still. **Play** moves the lens. Drag it to take over. Choose Clear, Regular and Frosted to compare the same waves through each material. The clip pauses when you leave Whitewater or hide the page. Reduce Motion restores the still photograph. The ordinary build works without a clip.

With Chrome and Playwright WebKit installed on a Mac, run `node site/scripts/test-aperture.mjs --surf target/Waves.html` to check the painted canvas, scene changes and Reduce Motion offline.

## Run the native app

Start in the root of a full `dev` checkout. Install stable Rust through rustup, Git, Python 3.11 or later, curl and tar. The first build downloads pinned dependencies. The executable embeds all three scenes.

### Create an editable app

Follow the [desktop setup](integration.md#run-the-development-slider) for your platform. Choose a new destination. On Windows use `python` in Git Bash.

```sh
python3 scripts/install --starter aperture ../aperture
cargo run --manifest-path ../aperture/Cargo.toml
```

Windows starts with opaque controls. Close the window and add `--locked --features windows-glass` to the second command for D3D11. In [Ubuntu ARM64 on UTM](integration.md#ubuntu-arm64-in-utm), prefix the second command with `./scripts/ubuntu-software-vulkan`.

Edit `../aperture/src/main.rs` to change the lens or replace the JPEGs in `src/fieldwork/` and `src/aperture/` inside the new app. Rebuild after changing a scene.

To [export all 14 starters](integration.md#build-and-export-all-starters), run `python3 scripts/check-starters --export-bins ../glassloom-apps` from the checkout with a fresh output path. Launch `../glassloom-apps/aperture` on macOS or Linux. On Windows, choose `aperture.exe` for opaque controls or `aperture_d3d11.exe` for glass.

The commands below run the original example directly from the checkout.

### macOS

Use a [Metal-capable Mac with Xcode](integration.md#macos-setup). Reduce Transparency can make surfaces solid.

```sh
./scripts/prepare
cargo run --locked -p glassloom --example aperture
```

### Windows

Install [MSVC, the Windows SDK and Git Bash](integration.md#windows-setup). Run in Git Bash. The `windows-glass` feature enables D3D11. Omit the feature flag and its value for the opaque version.

```sh
GLASS_PYTHON=python ./scripts/prepare
cargo run --locked -p glassloom --features windows-glass --example aperture
```

For Windows 11 ARM64 in UTM, you can also [cross-build on the Mac](../ports/windows/arm64.md) with LLVM-MinGW on the path. Choose a fresh output name for each ZIP.

```sh
rustup target add aarch64-pc-windows-gnullvm
scripts/build-windows-arm64 -o target/Aperture-ARM64.zip aperture
```

Transfer the ZIP to Windows. Compare its PowerShell `Get-FileHash` SHA-256 with the digest printed by the builder, extract it and open `aperture.exe` in the signed-in desktop session.

### Linux

Install the [Linux build packages](integration.md#linux-build-packages). Build the dedicated Linux port, then start the binary from an X11 or Wayland session.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu --example aperture
```

On a desktop with a working Vulkan adapter, run `./target/ubuntu/debug/examples/aperture`. In [Ubuntu ARM64 in UTM](integration.md#ubuntu-arm64-in-utm), start with the software Vulkan launcher. It selects Mesa lavapipe for this command.

```sh
./scripts/ubuntu-software-vulkan ./target/ubuntu/debug/examples/aperture
```

### Play ocean footage in the native app

Use a local video that you have permission to show. The following commands use FFmpeg and a fresh directory to prepare 16 seconds of silent footage at 30 frames per second. Run them in a shell on macOS or Linux, or in Git Bash on Windows.

```sh
mkdir aperture-surf
ffmpeg -n -i "ocean.mp4" -t 16 -an -vf "fps=30,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720" -q:v 3 "aperture-surf/%06d.jpg"
```

Launch the native executable from the same directory. On macOS, for example, after building the example above, use the following command.

```sh
GLASSLOOM_SURF=aperture-surf GLASSLOOM_SURF_FPS=30 GLASSLOOM_SURF_SIZE=1280x720 ./target/debug/examples/aperture
```

Replace the executable with `./aperture.exe` on Windows or the Linux command above. For smooth playback, build with `--release` and use the corresponding `release` executable. The frame rate defaults to 30 and accepts 1–120, including fractional rates. The optional window size is in logical units and defaults to 1120 × 740.

Whitewater now starts with the clear circle moving, the crosshair hidden and the usual controls available. Drag the lens to take over. Pausing lens motion keeps the waves moving. The app decodes JPEGs on a worker thread and queues up to three frames. Use consecutive filenames starting at `000001.jpg`. Playback loops at the first missing number after at least two frames. A slow renderer can skip frames. Launch without `GLASSLOOM_SURF` for the original still scenes.

With a stationary lens, Aperture wakes for the next source frame or material change. Dragging and spring animations can still redraw between frames. In the [Mac playback test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/aperture/README.md#release-windows-with-ocean-footage), 30 fps footage needed 30 view renders per second between transitions on a 120 Hz display.

For a material comparison, add `GLASSLOOM_SURF_MATERIALS=1` to the same launch command before the executable. The lens stays near the center while the footage plays. Starting at three seconds, the picker switches to Regular, Frosted and Clear at two-second intervals. It repeats once and rests on Clear at 13 seconds. Selecting another material takes over from the demonstration.

## Exercise the lens

| Key | Action |
| --- | --- |
| 1, 2, 3 | Select Whitewater, Blue hour or Spectrum |
| M | Cycle Clear, Regular and Frosted |
| S | Cycle circle, tile and capsule |
| P | Play or pause automatic lens movement |
| A | Open or close Lens settings |
| G | Toggle the grid |
| Arrows | Move the focused lens by 8 logical units, or 40 with Shift |
| Escape | Cancel an active drag, dismiss settings or stop playback |
| R | Reset the scene, lens and settings |

Grab the lens to give it keyboard focus. Space also toggles playback when the lens has focus. Focused controls keep their own keyboard actions.

Scene, Material and Lens shape each have one Tab stop. Drag the selected capsule onto a neighbor and reverse direction. The glass follows the contact while the picture and lens keep their current values. Lift to commit or press Escape to cancel.

In the Web app, open **Lens settings** and turn on **Adaptive glass**. Each toolbar and picker follows the brightness of the artwork underneath. The sample lens stays on its chosen finish. Reset returns to the fixed appearance. To compare light and dark backgrounds by scrolling, [build the adaptive glass example](../ports/web/README.md#adapt-glass-to-the-backdrop).

On the Web, look for scene tabs below the pickers on a phone and at the top center on a wide screen. Left and Right activate adjacent tabs. Home and End select the first and last scenes. In the material and shape pickers, Left and Right preview a choice and Space selects it. Turn on Reduce Motion to switch finishes immediately.

The [Web app](../site/src/aperture/app.mjs) uses `mountTabDock` and `tabDockLayers` for the scene bar, `mountPicker` for the two values, `mountGlassButton` for actions and `mountPopover` for Lens settings. The [dock option](../ports/web/README.md#match-a-value-picker-to-a-tab-bar) gives both pickers the same shape and movement as the scene bar. Each group uses one glass capsule with a 4 px inset. [Compare the controls with SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/swiftui-27/README.md#matching-the-three-selection-shapes). Toolbar buttons share a glass surface. Play has its own surface. In [Rust](../crates/glassloom/examples/aperture.rs), the scene selector uses `GlassSegmentedPicker::on_shared_surface` for photo thumbnails. Each option keeps its accessible name.

On a tablet the selection measures 36 CSS px inside a 44 px plate. The entire 44 px height accepts input. Drag Whitewater across Blue hour to Spectrum, pause and reverse to Blue hour before lifting. The scene should stay on Whitewater until release. The photo build keeps the opaque image visible below a transparent glass canvas. Both canvases share the same bounds. The optional video build composites the full frame because a clip can contain transparency.

For an iPhone or iPad simulator, run `python3 scripts/capture-aperture-pair MODEL target/Aperture.html target/turns/MODEL` with each of `iPhone-17` and `iPad-A16` in place of `MODEL`. Then run `python3 scripts/check-aperture-pair.py --capture target/turns --output target/turns/review`. Compare the visible changes during each sweep and the intervals bracketing the incoming tint. A recording can miss a transition between frames.

Each relative timing window starts at the last frame with the old dominant tint and ends at the first with the new tint. Zero marks the first touch sample the app received across that tab boundary. A window can start before zero. If input skips a tab, the report omits relative windows for that run.

The comparison samples the glass away from the moving selection at seven points from 180 to 1,060 ms. On iPad it also samples above and below the selected label on two backgrounds. It checks Whitewater before the drag and Blue hour at 1,800 ms, after release. These readings measure the mean absolute difference between median SwiftUI and Web colors on a 0–255 scale. Check the paired images for the rim, symbols and lettering separately. Run `node site/scripts/test-aperture.mjs` to check scene and material label contrast over all three photographs at rest and during a scene hold.

To measure WebGL work separately, use fresh output folders under `target/work` and add `--compare-work previous.html` to each capture command. Run `python3 scripts/check-aperture-work.py --capture target/work --output target/work/review`. Each simulator runs the previous build, the current build twice, then the previous build again.

For the photo upload comparison, build `previous.html` from `5ec0175df`. With both builds in overlay mode, the check requires at least a 50% reduction in average photo pixels uploaded per frame in each launch order. It also reports the time from receiving each tab crossing to the first WebGL draw call returning. Use the paired screen recordings above to check visible tint timing separately. Delete the temporary run directories after reviewing the results.

1. Select **Blue hour**. Press near the edge of the circle and drag across the river. Reverse direction, then release and pick it up again during the spring return. Check that the point under your finger stays put at pickup.
2. Start another drag. Press Escape before releasing. The lens should return to its previous position and stay there when you lift.
3. Choose **Spectrum** and turn on the grid. In **Lens settings**, vary the size and toggle **Refraction** at the same position. Watch the lines crossing the rim. Hide **Crosshair** for an unobstructed view.
4. Switch shapes twice before the first transition finishes. Play the motion, then grab the moving lens. Playback should stop and the lens should follow your input.

For a headless browser check, follow the [agent setup](agent-inspection.md#first-replay) and use the [Web inspection protocol](agent-protocol.md). The following commands inspect the hierarchy and test two hit targets at phone width.

```sh
node site/scripts/inspect.mjs tree app/aperture --renderer webgl --viewport 390x844
node site/scripts/inspect.mjs verify app/aperture --renderer webgl --viewport 390x844 \
  --target aperture.sample --target aperture.play
```

For coding agents, read `selected` on the three scene tabs under `aperture.scenes` and `checked` on the six radios under `aperture.materials` and `aperture.forms`. Playback reports `pressed`. See [the recorded gesture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/gesture.jsonl) for a selection, drag reversal and settings inspection.

## Compare results

Compare the [SwiftUI and Web screenshots](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/swiftui-27/README.md) side by side. The study includes the SwiftUI reference, a measurement script and results for the lens interior and outer two points on each simulator.

Use the [recorded runs and limitations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/README.md) and the [design review](../site/design/contract.md). SwiftUI Liquid Glass, iOS 27 and iPadOS 27 are the design references. Frosted is Glassloom’s own composition. The browser adapts its layout and lens size to the viewport and shows size as a percentage. The desktop app reports points. Match the visible lens size before comparing screenshots.

Record the OS, renderer, display scale, window size, input method, accessibility settings and the step where the difference appeared. Distinguish injected contacts from physical touch and software rendering from hardware. A screenshot can show a displaced rim. Assessing motion and presentation timing requires a recording or a timed replay.
