# First swipe and repeat swipes in Inbox

See the [startup comparison](startup/README.md) for new measurements after changing the inspector and the swipe release.

All 24 swipes opened the message actions. On seven of eight fresh browser launches, the first swipe crossed a callback gap longer than 25 ms and moved more than 16 CSS px between samples. All seven large steps fell across a delayed interval. On the 16 repeats the longest callback gap was 20.1 ms and the largest step was 15.407 px.

| Renderer | Longest callback gap on each first swipe (ms) | Largest step on each first swipe (CSS px) | Longest gap on any retry (ms) |
| --- | ---: | ---: | ---: |
| WebGPU on Apple GPU | 18.3 / 267.7 | 12.702 / 99.988 | 18.9 |
| WebGL 2 with SwiftShader | 787.6 / 858.9 | 108.207 / 106.788 | 20.1 |
| Solid fallback | 1626.4 / 1844.9 | 108.810 / 113.471 | 18.2 |
| WebGPU with SwiftShader | 907.9 / 1078.1 | 96.600 / 108.244 | 18.3 |

Keep the first interaction when checking responsiveness. In run 2 the first move reached the listener 790.5 ms after its event timestamp. The largest position change came later, across 456.4 ms without a sample. The trace cannot distinguish a snap from smooth movement inside that gap. The issue also appeared with glass disabled. Investigate input delivery and browser startup before changing the spring.

## Reproduce

On December 29, 2026, headless Chromium 161.0.8219.4 on macOS 27.3.1 (Apple M2 Max) ran [Inbox](../../../examples/inspect/inbox/app.mjs) at 390 × 520 CSS px and 2× scale with `glassloom-cd2cf9068a881c56`. Both hardware runs verified a non-fallback Apple `metal-3` adapter. Each process received three identical 100 px emulated touch swipes with a Reset tap between them. The second round reversed the renderer order.

From the repository root, after [browser setup](../../../docs/agent-inspection.md#first-replay), run the [replay](replay.jsonl) once per configuration. Replace the two renderer options with `--renderer webgl`, `--renderer opaque` or `--renderer webgpu` for the software runs.

```sh
node site/scripts/inspect.mjs drive app/inbox --renderer webgpu --adapter hardware \
  --viewport 390x520 --capture never < evidence/verification/inspection-motion/replay.jsonl
```

The [samples](samples.jsonl) retain each `[ms,x]` in order. The moving box's y and size stayed fixed. Its reference row stayed at `[16,313.5,358,82]`. Each event records `[type,ms,observedMs,nextRow]`. Use [motion diagnostics](../../../docs/agent-protocol.md#find-jumps-and-delayed-callbacks) to compare the first step above the limit with its surrounding input.

The limits are diagnostic choices at 60 Hz. These two launches per configuration measure browser callbacks and DOM geometry under local load. Display presentation, GPU cost, physical touch, Safari timing and the cause of the delay remain unverified.
