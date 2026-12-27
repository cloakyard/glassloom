# GPUI Metal path texture allocation

On 27 December 2026 the probe ran the resize and path allocation methods
from GPUI 0.2.2 with and without the [lazy allocation patch](../../../../patches/gpui-0.2.2-metal-lazy-paths.patch).
The Mac used an Apple M2 Max and macOS 27.3.1.
The [recording](results.json) contains texture sizes from Metal’s
`allocatedSize` in bytes and successful `new_texture` calls in each step.

| Starting size in pixels | Eager, before first path | Lazy, before first path | Both, after first path |
| --- | ---: | ---: | ---: |
| 1920 × 1080 | 42,434,560 B | 0 B | 42,434,560 B |
| 3840 × 2160 | 169,738,240 B | 0 B | 169,738,240 B |

In both runs the lazy renderer deferred two allocations until the first
path. It reused the pair on a same-size update where the eager renderer
allocated two replacements. On a pathless resize to half width and
height, the lazy renderer dropped both references. The eager renderer
allocated 10,731,520 B at 960 × 540 and 42,434,560 B at 1920 × 1080.
The next path brought the two versions back to equal sizes.

## Input and scope

Each sequence starts with a fresh renderer shell and a pathless scene.
A synthetic scene with one path then triggers the same presence check
used after clipping. The probe repeats the drawable-size notification
with this scene, halves both dimensions with an empty scene, and
introduces a path at the smaller size. The same-size step exercises
a backing-size update explicitly. AppKit’s ordinary unchanged frame-size
callback exits early, so this step says nothing about how often it occurs.

The probe uses a Metal layer and real BGRA8 resolve and 4× MSAA textures.
The shell stubs pacing and supplies only the scene’s path list. It
submits no draws, presents no drawable and uses no pointer or touch input.
The reported sum covers the two textures held by the renderer at each
step. GPU residency, memory held by in-flight commands, total process
memory, first-path latency and rendering correctness remain unmeasured.
Once a path has appeared, both textures stay cached until the size changes.

## Reproduction

Start with a macOS release build of `glassloom-probe` and its prepared
GPUI source. This run reused the `presentation-trace` build's libraries.
Use the same Rust toolchain that built the libraries.
The release directory must contain a single variant of each direct
dependency. From the repository root run

```sh
python3 evidence/performance/metal/path-textures/measure.py \
  --release "${CARGO_TARGET_DIR:-target}/release" > target/path-textures.json
```

The runner reverses just the allocation patch in a temporary copy of
`.deps/gpui/src/platform/mac/metal_renderer.rs`. It compiles the two
sets of methods into separate executables with `rustc`. The probe
checks device identity, dimensions, sample counts, allocation counts
and equal resource sizes whenever both versions hold the textures.

## Live window checks

The same Mac ran the release probe with `--capture-paths` and
`--capture-shapes` in both light and dark appearances. The [window
comparison](windows.json) records the SHA-256 of the decoded RGBA8 pixels
of each full AppKit window before and after the renderer changes. Each
capture used the fixture's own pointer events and 2× backing scale.

All eight path frames and 35 of the 36 shape frames matched exactly.
In light `shift-3`, two pixels at (894, 382) and (894, 433) changed
from green 216 to 217. Red, blue and alpha matched. The stored hashes
can identify identical reruns. These captures did not measure the cost
of the first path on screen.
