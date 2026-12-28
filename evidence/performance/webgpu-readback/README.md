# Offscreen WebGPU readback

On 28 December 2026, Metal on an Apple M2 Max running macOS 27.3.1
(26C91) and Node 26.15.1 returned identical RGBA bytes for all 36 frames.
The baseline at `07ba796d2` used `@vgpu/adapter-node` 0.7.1 with
`webgpu` 0.4.0. Direct `webgpu` 0.6.2 combined each draw and copy into
one submission (72 → 36) and reused one staging buffer, growing it once
at 3× (36 → 2 allocations).

Run from the repository root with a working WebGPU adapter.

```sh
npm ci --prefix scripts/webgpu --ignore-scripts
node evidence/performance/webgpu-readback/replay.mjs
```

To reproduce the baseline in isolation, run a separate Node process.

```sh
old=$(mktemp -d)
git archive 07ba796d2 scripts/webgpu ports/web shaders | tar -xf - -C "$old"
npm ci --prefix "$old/scripts/webgpu" --ignore-scripts
node evidence/performance/webgpu-readback/replay.mjs --baseline "$old/scripts/webgpu"
```

Each run checks the [recorded counts](results.json). Compare the two
printed digests on the same adapter. Add `--check-recorded` to require
the recorded Metal digest too. Other drivers can round pixels differently.

The held-control suite also passed on Linux ARM64 with stock Mesa
25.0.7 llvmpipe and with the SwiftShader driver from Playwright's
Chromium headless shell 161.0.8219.4. Both were software Vulkan runs.
The [sampler precision setting](../../verification/vulkan-sampler/README.md)
used for the separate Python reference replay was off.

The input is a 128 × 52 pt stripe chart at 2× and 3× in dark and light,
with held slider, switch and picker lenses at opacity 0, 0.5 and 1.
The digest hashes the ordered, newline-joined hex SHA-256 hashes of
the frames. `stagingBytes` sums requested MAP_READ buffer sizes. Both
runs returned 6,230,016 bytes. This measures API calls and allocation
requests only. GPU residency, latency, browser presentation and native
visual fidelity remain outside this test.
