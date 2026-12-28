# Texture requests on the first WebGL retry

On December 28, 2026, the offline Orbit player requested **3,870,400 fewer bytes** of RGBA texture storage on a successful 1× retry. That saves 42.7% of the previous retry on this scene. The reduction is exactly one 820 × 1180 texture. It leaves the initial high-density render unchanged.

| WebGL 2 path | Backing pixels | Texture requests in bytes | Draws |
| --- | ---: | ---: | ---: |
| Normal start | 1318 × 1896 | 13,444,092 | 5 |
| Previous automatic retry | 820 × 1180 | 9,060,964 | 5 |
| Fresh 1× start | 820 × 1180 | 5,190,564 | 5 |
| Automatic retry, direct copy | 820 × 1180 | 5,190,564 | 5 |
| Automatic retry, first direct copy rejected | 820 × 1180 | 9,060,964 | 7 |

The [probe](../../../../../site/orbit/measure-allocation.mjs) runs Chromium 161 on macOS 27.3.1 with an emulated touch display. It disables the WebGPU adapter and returns `OUT_OF_MEMORY` after real draw calls and an otherwise clean driver check. In a separate page it also skips the first flipped copy from the canvas on recovery and reports `INVALID_OPERATION`. The [renderer](../../../../../ports/web/webgl.mjs) keeps the snapshot, adds a single offscreen target and replays before presentation. Counts include mip levels and foreground ink up to the first live frame. They exclude canvas backing, driver padding, temporary copies and actual GPU residency.

Compare [previous Metal](old-metal.json) with [current Metal](metal.json) and [previous SwiftShader](old-swiftshader.json) with [current SwiftShader](swiftshader.json). In each renderer the full-page PNG hashes match across the previous retry, direct retry and rejected-copy retry at rest, with the seek thumb held and after lift. The three current Metal runs returned identical reports. The previous player used `glassloom-84ed4bbe65a7583e` and the current one uses `glassloom-5c8637166b952d8e`.

An early wall-clock comparison on Metal differed by one channel step at 29 of 3,870,400 pixels around the held thumb. To compare the same pose, the probe now drives the spring through 60 frame timestamps per contact and release. It waits for full lift or the complete return of the solid thumb, drains the GPU and checks that release restores the initial image exactly. This compares paint at controlled times. It cannot measure touch latency.

## Repeat the checks

Build the [offline file](../../../../../site/orbit/README.md) and run these from the repository root. The Metal command requires Apple silicon.

```sh
node site/orbit/measure-allocation.mjs Orbit.html --verify
node site/orbit/measure-allocation.mjs Orbit.html --verify --apple-gpu
node site/orbit/test.mjs Orbit.html "WebGL 2"
```

For a previous player that always uses the larger target, omit `--verify`. Compare the second entry in `retry`. The last command also loses a context before the first frame is confirmed. In a separate test it exhausts both attempts, advances to Blue Hour in opaque mode, retries through the settings menu and checks the track and backing size through rotation.

## Packaged renderer

On the same M2 Max, [Chrome](chrome-validation.json) and [WebKit](webkit-validation.json) each passed 100 rotations, 100 panel resumes, 100 tab restores and 100 page restores per backend with WebGPU and WebGL 2. Each used the extracted Web preview with SHA-256 `97c82a2de0c0a9a7b4ef1aa3a00ff34a88e74e9241740bd1ce5b58b1e82de34e`. Run the [hardware test](../../../../../site/scripts/test-apple-gpu.mjs) with the extracted directory.

```sh
node site/scripts/test-apple-gpu.mjs glassloom-web chrome validation chrome-validation.json
node site/scripts/test-apple-gpu.mjs glassloom-web webkit validation webkit-validation.json
```

The [iPhone and iPad tests](../recovery/README.md) check real WKWebView contexts on simulators. The hosted graphics failures and on-device memory limits still need separate checks.
