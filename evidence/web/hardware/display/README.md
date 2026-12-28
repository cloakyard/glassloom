# Display timing for the packaged glass fader

On December 28, 2026, Chrome 159.0.8154.113 and Playwright WebKit 27.2 ran the same extracted Web ZIP on one Apple M2 Max. The host ran macOS 27.3.1 (26C91) on the built-in 3456 × 2234 display at 2×. The module was `glassloom-10ab0f2a849e792b`, ZIP SHA-256 `962dabaac744babed0ae7dcffac3b26278463119c41e439b32aca7b7021bd594`. All 83 package files matched their checksums.

## What changed on the display

[Playwright](../../../../site/scripts/web-fader-display.mjs) pressed Home and End alternately on the **Glass strength** slider in a 720 × 480 CSS pixel window. The browser controlled the native range. Home selected Clear in Chrome and Frosted in WebKit. Each trace starts at Clear and visits the opposite end 24 times, with at least 140 ms between key presses. Each edit had to report the correct accessible value.

The [display filter](../../../../reference/interaction/WebFaderDisplay.swift) included only the test window and sampled a 100 × 16 pt strip. The saved rows contain a ScreenCaptureKit presentation timestamp and the mean red values for two segments. The 4-pixel segment crosses the filled track. The 56-pixel segment measures the glass over the blue backdrop, away from the control and text. In the opaque run the second segment must stay white. The checker rejects missing changes, returns to an earlier value before the next press and ambiguous colors.

Times below run from the host's scripted key request to the first matching sample in the filtered display stream. The clock comparison uses the shortest of 16 round trips at each end. The largest estimated synchronization uncertainty was 0.023 ms. Raw times are relative to the first key. Each p95 is the 23rd value in a sorted set of 24 observations.

| Run | Renderer | Track p95, ms | Glass p95, ms | Same sample |
| --- | --- | ---: | ---: | ---: |
| [Chrome](chrome-display.json) | WebGPU | 26.08 | 26.08 | 24/24 |
| [Chrome](chrome-display.json) | WebGL 2 | 25.20 | 25.20 | 24/24 |
| [Chrome](chrome-display.json) | Solid | 23.45 | — | — |
| [WebKit](webkit-display.json) | WebGPU | 32.71 | 32.71 | 24/24 |
| [WebKit](webkit-display.json) | WebGL 2 | 33.22 | 33.22 | 24/24 |
| [WebKit](webkit-display.json) | Solid | 30.27 | — | — |

These measurements include automation and browser event dispatch. The display stream can omit intermediate frames. A simultaneous observation means both changes were first visible in the same captured sample. Physical input latency, panel scanout, sustained touch and SwiftUI performance require separate measurements.

## Order and recovery

[Chrome](chrome-validation.json) and [WebKit](webkit-validation.json) used the default hardware paths on this Mac. The runner checked the adapter associated with each device request and the unmasked WebGL 2 renderer. Each API drew overlapping glass, reversed the order, clipped the upper layer and restored every byte. The sequence started at the automatic scale, visited 1×, 1.25×, 1.5× and 2×, then returned to automatic sizing. The [scroll study](../motion/README.md) measures both orders against SwiftUI separately.

All 2,000 first frames after rotation, panel resume, tab restore and page restore matched the expected images. Another 600 keyed frames matched fresh draws. WebGPU device destruction and WebGL 2 context loss exercised automatic recovery and manual retry. With the APIs unavailable, Volume moved from 50% to 51% by keyboard. Validation ran alongside consumer checks. Its readback durations are diagnostic. The timing and display stages ran separately after those checks.

## Frame workload

Each of the 52 cases delivered all 60 paints. The 40 live cases each submitted 60 frames. Twelve opaque cases submitted no glass. All 1,664 idle callbacks were free of extra paints and submissions. The table gives the p95 from invalidation to the observed completion of the GPU queue or fence with 24 controls. Each cell compares independent controls with shared rows, in milliseconds.

| Engine | Renderer | 1920 × 1080 | 3840 × 2160 |
| --- | --- | ---: | ---: |
| [Chrome](chrome-timing.json) | WebGPU | 18.9 → 13.9 | 19.2 → 14.6 |
| [Chrome](chrome-timing.json) | WebGL 2 | 16.9 → 18.5 | 19.1 → 16.0 |
| [WebKit](webkit-timing.json) | WebGPU | 27.0 → 21.0 | 27.0 → 22.0 |
| [WebKit](webkit-timing.json) | WebGL 2 | 34.0 → 35.0 | 43.0 → 37.0 |

Sharing lowered the observed WebGPU p95 in all four comparisons. It raised the WebGL 2 p95 at 1080p in both browsers. This is one run per layout. The 4K render area exceeds the physical panel. Completion includes JavaScript scheduling and excludes any preceding wait for an available queue slot. See the complete reports for the 1, 8 and 24 control runs, wait times and callback cadence. The [remaining release work](../../../../docs/roadmap.md#release-milestones) includes mobile hardware and additional GPUs.

## Reproduce

Run the first two commands on any host with the project Node version. They verify the archived display, adapter, recovery and frame evidence and reject nine corrupted traces. For a fresh run use a logged-in Apple silicon Mac with a 2× display, Xcode, installed Chrome and Playwright WebKit. The display stage needs Screen Recording permission and may use Accessibility to bring the test window onto the main display. It never changes either permission. Use a new directory and keep the Mac quiet during timing.

```sh
node site/scripts/test-fader-display.mjs
node site/scripts/check-apple-gpu.mjs evidence/web/hardware/display --display

mkdir -p target/fader
export GLASSLOOM_DISPLAY="$PWD/target/fader/recorder"
xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/WebFaderDisplay.swift -o "$GLASSLOOM_DISPLAY"
for phase in validation timing display; do
  for engine in chrome webkit; do
    node site/scripts/test-apple-gpu.mjs /path/to/glassloom-web "$engine" "$phase" \
      "target/fader/$engine-$phase.json" || exit 1
  done
done
node site/scripts/check-apple-gpu.mjs target/fader --display
```

The [portable replay](../../../../docs/integration.md#test-on-a-phone-or-another-computer) also ran twice in each of Chromium 161, Firefox 162 and WebKit 27.2 at a simulated 2.625×, with both APIs and with both disabled. Each run used a local file without network requests. The solid slider accepted the next edit. Only device testing can establish mobile support.
