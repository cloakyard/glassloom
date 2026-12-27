# Intermittent cached backdrop redraw

On macOS 27.3.1, headless Chromium 161.0.8219.4 using the SwiftShader flags from [the Web consumer](../../../site/scripts/test-web-consumer.mjs) switched to the opaque fallback twice during [backdrop reuse](../../../site/scripts/check-backdrop-reuse.mjs). Both failures were in WebGL 2 on cached frame 14. The final pass reported `0x502` (`INVALID_OPERATION`) after the backdrop key changed. The renderer checks the completed pass, so these observations do not identify the failing WebGL call.

| Web version | Test | Observation |
| --- | --- | --- |
| `glassloom-5e6f4bd6f60890d1` | Full source run | Frame 14 failed |
| `glassloom-2c428c2279678393` | Full source run | Passed |
| `glassloom-2c428c2279678393` | First extracted preview run | Frame 14 failed |
| Same preview | Isolated backdrop check | Both backends matched all 150 frames |
| Same extracted files | Full run with driver warning collection | Passed |

The repeat left the initial failure unexplained. The test now prints relevant browser warnings on failure. Pixel comparisons, renderer choice and failure conditions remain unchanged. The earlier `glassloom-2c428c2279678393` preview had SHA-256 `6ef244d70c5db566333325ce94eed7d9e2f7704ffa3a68acaaaf63f169d5c167`.

To repeat with the unpacked preview, point `GLASSLOOM_WEB_PACKAGE` at its `glassloom-web` folder and run `npm --prefix site run test:web-consumer`. Keep the first failure, including browser warnings. A comparison on physical GPU hardware remains open.

## Follow-up on the framebuffer bindings

Chromium later reported a blit feedback loop during a full comparison. The read and draw framebuffers were the same. The original frame 14 log did not include that warning, so the original failure's cause remains uncertain.

Two [regression checks](../../../site/scripts/check-backdrop-reuse.mjs) now change one actual WebGL binding immediately after a canvas transfer. The first puts the snapshot on the draw side after uploading the backdrop. The second puts it on the read side after uploading foreground artwork. Each check requires a single transfer, the same live snapshot, and pixel equality with a fresh render. Both failed on `glassloom-2c428c2279678393` with the same blit feedback warning.

The [new transfer path](../../../ports/web/webgl.mjs) restores the active target and explicitly sets both sides before copying. No retry, error suppression or snapshot replacement is involved. On macOS 27.3.1, Chromium 161.0.8219.4 with SwiftShader passed both disturbed transfers, all 150 WebGL comparisons, 12 cycles of each restore path and 12 rotations on the isolated renderer build `glassloom-af2138ede909aadc`. The same run passed 170 overlay frames and three artwork revocations without stale draws. This establishes the repair for the reproduced binding faults. Other intermittent failures and physical graphics drivers require separate checks.

For `glassloom-f40039a51df5a9ef`, Chromium passed the full comparison twice, once from source and once from the extracted preview with SHA-256 `4fd6b1cd43c629ba27ff7a4f9538520fc937e4e6a663cd44b382f4044a2bf9f2`. Both runs included the disturbed transfers and cached frame 14.

The [consumer receipt](../consumer.json) for `glassloom-eac2c5c59403f4aa` includes the slotted contact and fast switch changes. The source and unpacked runs again passed the Chromium checks above, plus the standalone consumer checks in Firefox and WebKit. The React tests passed on the same extracted preview. Its SHA-256 is `3e3c0c70e4725db0bb9124a53d0c454d1252655454ab2fc668f85a4cf03cc9a6`.

## Intermittent error during presentation

On macOS 27.3.1, Chromium 161.0.8219.4 with SwiftShader reported another framebuffer feedback loop on `glassloom-ff394079d97ab360`. The full consumer failed on **reference frame 100**, while comparing overlapping lenses with independent live canvases. The same Chromium check passed on an unmodified rerun. The failure preceded the deliberately disturbed transfers on the cached surface.

An isolated WebGL 2 replay failed on reference frame 115 after the live artwork had been removed. A diagnostic replay then recorded the first error on cached frame 7. Chromium reported that the read and draw framebuffers were the same. Immediately before the failing blit, WebGL exposed distinct bindings, a snapshot framebuffer for reading and the canvas for drawing.

```text
WebGL copy trace cached frame 7 step 1033 after blitFramebuffer FBO 23 to canvas [0,0,393,157,0,157,393,0] (0x502)
```

This was a full 393 × 157 presentation with a vertical flip. Two traced runs of the isolated command below reproduced the same warning, bindings, coordinates and error on cached frame 5 at step 1029. An untraced run between them passed all 150 comparisons. The cause of the discrepancy between the browser warning and exposed bindings remains open, as does the precise operation that failed on frames 100 and 115.

### Reproduction

From the repository root, run the [small regression](../../../site/scripts/test-webgl-copy-trace.mjs) and the [isolated replay](../../../site/scripts/check-backdrop-reuse.mjs) separately.

```sh
node site/scripts/test-webgl-copy-trace.mjs
node site/scripts/test-web-consumer.mjs --webgl-reuse
GLASSLOOM_TRACE_WEBGL=1 node site/scripts/test-web-consumer.mjs --webgl-reuse
```

The small test checks a red pixel and deliberately blits a framebuffer onto itself. With tracing both off and on, the caller must receive the original `0x502` exactly once and still see an independent `0x500` error. The isolated replay uses the ordinary pixel and resource assertions, including 12 cycles of each restore path.

To retain the full Chromium workload, replace `--webgl-reuse` with `--chromium-only`. The trace applies only to the WebGL 2 backdrop comparison. It records the first error, the zero-based reference or cached frame, and a running operation number. Framebuffer numbers identify WebGL objects within that page. Synchronous checks change timing, so keep the first failure and compare with an untraced run. No product retry was added.

## Direct presentation from the snapshot

The feedback warning persisted when an experimental renderer bound only
one side to the snapshot. Four of 12 isolated runs of that variant failed.
The original renderer failed five times in the same 12-run sequence.
Each sequence included four runs with tracing, so the counts do not
estimate a failure rate for normal use.

On `glassloom-ad69a4b4270be43b`, a direct full-canvas WebGL scene presents
the snapshot with one triangle. The fragment shader fetches level zero
at integer coordinates with the rows reversed. This replaces the clear
and the screen blit. The opaque renderer links a second program at startup.
The [consumer report](../consumer.json) counts presentations separately
from lens and artwork draws. The eight cached overlap frames still drew
eight lenses with no new paints or uploads. There were also eight
full-screen presentations. No additional texture was allocated.

Four mixed comparisons kept the original `ff394079d97ab360` renderer
for fresh reference frames and used the new module for cached frames.
All 600 frames matched byte for byte in Chromium 161.0.8219.4 with
SwiftShader. Three runs had tracing enabled. Each also exercised
12 rotations and 12 cycles each of panel, tab and page restoration.
The bare canvas test compares the entire output to the input pixels
including distinct first and last rows.

The same 12-run sequence on the new module passed 11 times. The failure
was an untraced reference frame 62 with overlapping lenses and a blit
feedback warning. Eight more traced runs and six runs logging the blit
coordinates without extra error checks all passed. The new direct path
eliminates the specific full-screen blit seen on cached frames 5 and 7.
Inter-layer copies, partial overlays and offscreen presentation still use
blits. The precise operation at frame 62 and physical GPU behavior remain
open. Both the production error check and opaque fallback remain active.

## Reference frame 62 recurred

The [extracted preview](overlap-62.json) of `glassloom-bb95361519b2b609`
hit the same warning on WebGL 2 reference frame 62. The ordinary source
run passed. In the first package run, Chromium 161.0.8219.4 with SwiftShader
switched to an opaque surface. The unchanged package passed a full rerun.
With tracing enabled the isolated comparison matched all 150 frames and
completed 12 cycles each of rotation, resume, tab restore and page restore.

Frame 62 has overlapping foreground layers and precedes the deliberate
binding disturbances. The direct opaque path uses a triangle for presentation
but still blits the earlier layer into the snapshot. That copy is a candidate
for investigation. The untraced end-of-pass error cannot identify the
operation or establish a driver cause. This remains open.

## Tiled copies for overlapping opaque lenses

The WebGL 2 comparison above reproduced the feedback warning again on
macOS 27.3.1 (26C91), Chromium 161.0.8219.4 with SwiftShader. The input
was a scripted overlap and artwork sequence, including a moving upper
lens. No physical gestures were involved.

| Modules used for fresh and cached rendering | Isolated checks | Observation |
| --- | --- | --- |
| Both `glassloom-bb95361519b2b609` | 5 of 6 passed | The third run failed on reference frame 62 without tracing |
| Both `glassloom-d6ff3f3e540270cb` | 6 of 6 passed | Each matched all 150 frames |
| Previous reference, revised cache | 3 of 3 passed | All 450 frames matched byte for byte |

Each group included two traced runs. The comparisons used the original
[backdrop replay](../../../site/scripts/check-backdrop-reuse.mjs) with
12 cycles each of rotation, panel, tab and page restoration. For the
mixed check each surface imported its own renderer and used the same
verified shader. These small runs cannot estimate a failure rate.

The [renderer](../../../ports/web/webgl.mjs) now copies lower writes
through one reusable 128 × 128 tile. The existing presentation shader
reverses the rows into the snapshot. Eight fresh overlap frames added
24 small draws. The cached drag still needed eight lens draws, eight
presentations and no copies, repaints or uploads. The tile requests
48 KiB for RGB8 or 64 KiB when the supplied canvas has alpha. With the
opaque pair, the [memory check](../../../site/scripts/measure-recovery.mjs)
counted 758,604 texture bytes and 512 buffer bytes when active and after
each restoration, and zero of both after suspension and destruction.
These counts exclude driver padding and the browser's display buffers.

The updated replay requires zero framebuffer blits throughout the direct
scene. It also compares the snapshot against a separate lower-only draw
at 259 × 131 in both alpha modes. All rows matched, including the three
remaining columns and rows at the edges of six tiles. Run
`node site/scripts/test-web-consumer.mjs --webgl-reuse` to repeat the checks.
The fallback and error reporting stay enabled. The original driver cause,
other paths that use blits and physical GPUs still need separate validation.
