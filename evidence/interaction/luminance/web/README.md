# Adaptive foreground on Apple silicon

**All 352 measured label cases reached 4.5∶1 after the change.** A narrow white detail used to disappear into white letters. A moving edge could obscure the first or last letter. The same scenes now get a local solid backing where one ink alone is insufficient.

![A thin stripe and three split positions before and after scanning the label](edges.png)

## What changed

[Five samples](before.json) missed details between the sample points. The [revised build](contrast.json) checks the entire small label box when the app supplies label elements with the `gl-legible` class and loads `layout.css`. Each of these boxes fits the 64 KiB limit. [Integration example](../../../../ports/web/README.md#adapt-text-to-the-glass)

| Public Web module | Static cases below 4.5∶1 | Moving edge stops below 4.5∶1 | Fully covered glyph pixels below 4.5∶1 |
| --- | ---: | ---: | ---: |
| `glassloom-641c2cd8096f0b8e` | 8 / 240 | 28 / 112 | 3,126 / 257,136 |
| `glassloom-3fd6eacff934d684` | 0 / 240 | 0 / 112 | 0 / 257,136 |

The new minimum was 4.9225∶1 on blue with dark Regular glass. During the edge sweep it was 5.1727∶1 at −16 CSS px in light Regular. The backing appeared in 84 static cases and 76 edge stops. Both engines and both backends made the same ink and backing choices for each appearance. Disabling adaptation restored the original pixels byte for byte. Destruction restored inline color, priority and backing state.

**The whole-panel shortcut has a different scope.** With `adaptiveForeground: true` and a transparent panel, all 240 ink choices matched the five sampled points. Across the actual glyphs, 80 cases still had a low-contrast pixel. The panel attribute alone paints no backing. For text over detailed imagery, pass individual label elements and style them with `gl-legible`.

## Captures

![Clear and Regular labels in light and dark appearances over all 15 fields](labels.png)

The sheets use unscaled crops from headed Chromium WebGPU screenshots. Playwright ran Chromium 161.0.8219.4 and WebKit 27.2 on an Apple M2 Max under macOS 27.3.1 (26C91). WebGPU reported a non-fallback Apple adapter in each browser. WebGL 2 reported ANGLE Metal on Apple M2 Max in Chromium and Apple GPU in WebKit. Both modules came from the development package builder.

The public surface hosted untinted 160 × 48 CSS px capsules at 2× with a centered 17 px semibold system label. Material strengths were 0 and 0.5. Nine solids and two centered splits follow the [SwiftUI simulator matrix](../apple/README.md). The additional fields use alternating 8 px stripes, a [photo](../../../../reference/groups/coffee.png), the same photo with a dark and light overlay, and a 3 px white line beginning 5 px right of center.

This opt-in foreground behavior differs from the stationary SwiftUI default, which followed appearance on iOS and iPadOS 27.3. **Optical differences remain.** For example, the bare center on black in light appearance measured `#202020` on Clear in both the browser and the [iPad simulator](../apple/pad.csv). On Regular, the browser gave `#6B6B6B` against the simulator’s `#858585`. Dark Regular over white measured `#ACACAC` against `#B9B9B9`. These are spot checks of the bare center against stroke-area samples.

## Measurement and replay

The [capture script](../../../../site/scripts/test-luminance.mjs) drives the package through `mountSurface`, `setLayout` and `invalidate`. Input was scripted. It moves the black-to-white boundary through seven positions from −40 to +40 CSS px, revisits four on the way back and checks the result after five more changes on consecutive animation frames. Each burst settled on white ink without a backing. Eight subsequent animation callbacks per run caused no extra draw or read.

The [grader](../../../../site/scripts/test-luminance-report.mjs) pairs each text screenshot with the same scene with only the ink hidden. It checks the pixels that were pure white in a white-on-black text mask and pure black in the reversed mask. The intersection yields 757 pixels in Chromium and 704 in WebKit per label. It verifies the actual ink and solid fills and measures the minimum linear sRGB contrast against the backing or glass at the same coordinates. Static choices also have to match the independently measured luminance extremes of the entire box.

Each JSON row gives the bare glass center RGB, ink, backing, minimum ratio, covered pixels and count below 4.5∶1. Its `panel` array gives the whole-panel ink, requested backing attribute, unbacked minimum and low pixel count. The `steps` list covers the seven unique positions for each material. The earlier report retains the failing pixels and decisions.

From the repository root on an Apple silicon Mac with the site dependencies and Playwright browsers installed, use a fresh output folder.

```sh
work=target/luma/web/replay
mkdir -p "$work"
node ports/web/build.mjs "$work/package"
node site/scripts/test-luminance.mjs "$work/package" "$work/chromium" chromium
node site/scripts/test-luminance.mjs "$work/package" "$work/webkit" webkit
node site/scripts/test-luminance-report.mjs "$work/report" "$work/chromium" "$work/webkit"
```

The grader accepts an optional final path to the earlier Chromium capture directory for the paired sheet. It fails if a label misses the threshold or the expected area decision.

### During motion

Append `--cadence` to each capture command to compare the inline color and backing with their settled values during 18 changes of direction or position. The extracted ZIP `72350a946a00` reproduced the static and stopped [contrast report](contrast.json) byte for byte. **While the boundary moved on every animation callback, the label could lag the background.** On this run 110 of 288 label observations differed from the settled choice for that position.

| Browser and renderer | Different choices, light | Different choices, dark | Additional callbacks to the final choice |
| --- | ---: | ---: | ---: |
| Chromium WebGPU | 17/36 | 22/36 | 2 |
| Chromium WebGL 2 | 13/36 | 16/36 | 3 |
| WebKit WebGPU | 12/36 | 12/36 | 1 |
| WebKit WebGL 2 | 10/36 | 8/36 | 2 |

When the probe held each position for four callbacks, all 288 choices matched by the third callback. No additional reads completed over the eight callbacks following recovery in either sweep. These measurements describe DOM state during asynchronous GPU readback. A different choice can still be legible. Browser callbacks cannot establish the contrast or duration of a presented frame.

### Search preview recheck

The [Search sweep](search-cadence.json) used the extracted ZIP `483caf580053` on the M2 Max, with Chromium 161.0.8219.4 and WebKit 27.2. The full settled contrast report matched [the earlier report](contrast.json) except for the module identifier. All 240 static cases and 112 edge stops passed. No fully covered glyph pixel fell below 4.5∶1.

When the boundary moved on every callback, **120 of 288** choices differed from the settled choices. Chromium WebGL 2 in dark appearance accounted for 32 of 36 observations in that condition. When the probe held each position for four callbacks, 96 choices differed on the first, 48 on the second and zero on the third and fourth. No extra reads followed recovery. Simulator and consumer tests ran concurrently. The sweep shows that lag persists and depends on scheduling. It cannot isolate a performance change between builds.

The pixel test measures settled frames. It excludes antialiased edges, transitions between reads, touch and pointer input, oversized labels, accessibility overrides, other scales and physical screen output. It establishes neither a contrast guarantee for arbitrary content nor visual parity with native controls.

### Close preview recheck

On the M2 Max, the [extracted preview](close-cadence.json) `15a23751e799` reproduced the settled report except for the module identifier. With label adaptation enabled, 240 static cases and 112 edge stops passed across Chromium 161 and WebKit 27.2 in both appearances. The minimum ratios were 4.9225∶1 and 5.1727∶1 respectively. The panel-level option missed 80 static cases. Use individual label bounds for text on varied backgrounds.

**A moving background still exposes readback lag.** With a new position every callback, 132 of 288 observations differed from the settled choice, compared with 120 previously. Chromium WebGPU accounted for 65 of the differences, up from 33. Chromium WebGL 2 went from 45 to 25. Both WebKit counts stayed the same. When each position lasted four callbacks the differences were 96, 51, 0 and 0. No reads followed recovery. Other tests ran concurrently and these counts vary with scheduling.

For the separate case of a moving label over a fixed scene, the [two extracted previews](close-label.json) reproduced every color choice from the isolated experiment below. That experiment changes the order in which an active layer and a WebGL 2 readback can run. It does not cover a host repainting the background on every callback.

### Moving a label over fixed glass

A [paired WebGL 2 replay](moving-label.json) found that a label could stay white for an entire drag. Each new position invalidated the previous read before WebGL could check whether it had finished. The [surface](../../../../ports/web/surface.mjs) now schedules the next active geometry check after the renderer has booked its zero-timeout fence poll. A ready result can reach the label before the next draw.

| Isolated Web module | Wrong colors in 48 draws | Completed reads during motion | Extra callbacks to final color |
| --- | ---: | ---: | ---: |
| `glassloom-9073601a6dee7105` | 24 | 23 | 2 |
| `glassloom-0e3b21b3d7ae7e66` | 7 | 47 | 0 |

Each row gives the result of **each** of two runs in Chromium 161.0.8219.4 and two in WebKit 27.2 on an M2 Max running macOS 27.3.1. Both browsers ran the builds in original, revised, revised, original order. Only `surface.mjs` changed. Both builds kept a single transfer in flight. The revised build completed more reads because it could start a new one on each draw.

The [script](../../../../site/scripts/measure-moving-label.mjs) moves one `gl-legible` span over a stationary 240 × 48 CSS px Clear capsule at 2× in light appearance. Every six animation callbacks the label jumps between the black and white halves. The other moves advance 3 CSS px within a half. The expected inline color is white over black and black over white. The revised build still showed the previous color on the first draw after each of seven crossings. This measures DOM color at submission with scripted motion. Moving backgrounds, hardware touch, displayed pixels and WebGPU require separate checks.

To repeat from the repository root with the site dependencies and both Playwright browsers installed, build the reference twice with the current surface substituted in the second copy. Compare the module identifiers and surface hashes in the output with the recorded run.

```sh
work=$(mktemp -d)
mkdir "$work/source"
git archive 4db910cbe LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs |
  tar -x -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/before"
cp ports/web/surface.mjs "$work/source/ports/web/surface.mjs"
node "$work/source/ports/web/build.mjs" "$work/after"
node site/scripts/measure-moving-label.mjs "$work/before" "$work/after" > "$work/moving-label.json"
```

### Revisiting the same backgrounds

The [Glass strength demo](../../../../ports/web/example/app.mjs) opts into `foregroundHistory` for the two gradients. The [packaged run](history.json) used `glassloom-ce8d5e4c4f8d543e` from ZIP `e559e8e6c310` on Apple M2 Max, macOS 27.3.1, Chromium 161 and WebKit 27.2. Each engine exercised WebGPU and WebGL 2 at 2× in both appearances. The [settled pixel report](contrast.json) reproduced exactly apart from the module name. All 240 stationary labels and 112 stopped positions passed 4.5∶1, with minima of 4.92 and 5.17. Applying one foreground to the panel still missed 80 of the 240 stationary cases.

The moving test puts two labels over a black and white edge at 18 successive positions drawn from seven distinct backgrounds. Each callback contributes 288 comparisons across the eight runs. A difference means the DOM ink or backing disagreed with the settled choice for that exact position. These counts do not establish displayed contrast while moving.

| One move per callback | GPU transfers during the sweep | Differences out of 288 | Longest recovery in callbacks |
| --- | ---: | ---: | ---: |
| History off | 98 | 150 | 3 |
| First sweep with history | 69 | 118 | 2 |
| All seven backgrounds measured | 0 | 0 | 0 |
| History off again | 100 | 166 | 3 |

Only the starting position was already sampled on the first sweep. For the repeat sweep we allowed each of the seven reads to finish before measuring. With four callbacks per move, the first, second and subsequent callbacks had 32, 19 and zero differences on the first sweep. The measured sweep matched on every callback, with no transfers. Both uncached passes needed 144 reads at that pace. None of the runs requested additional reads in the eight idle callbacks.

The first pass varies with driver completion. An earlier run on this module recorded 128 differences on first visits and 132 and 155 with history off. Reuse applies to previously measured, immutable pixels. New images and continuously moving video can still show a previous color. The [deterministic tests](../../../../site/scripts/test-foreground-history.mjs) cover expiry, late failures, cache limits, detached targets and restoration of the host styles.

To repeat, set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` directory. Use GPU-enabled browsers with a display.

```sh
node site/scripts/test-foreground-history.mjs
for engine in chromium webkit; do
  node site/scripts/test-luminance.mjs "$GLASSLOOM_WEB_PACKAGE" "target/ink/$engine" "$engine" --history
done
node site/scripts/test-luminance-report.mjs target/ink/report target/ink/chromium target/ink/webkit
```

The report writes `contrast.json` and `history.json`. The latter includes both totals and per-engine observations.
