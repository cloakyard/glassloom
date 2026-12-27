# How long an agent waits for the native slider

December 27, 2026 · Apple M2 Max · macOS 27.3.1 · Xcode 27.3 · Rust 1.101 · Python 3.15.3 · Node 26.15.1. The fixture used a hidden 360 × 200 pt GPUI window, Light appearance, standard motion, contrast and transparency, and 2× Metal readback. The input simulated GPUI activation, focus and Right arrow. Each process started at 50 and checked a single change to 55.

## Repeating the same request

The [first version](before.json) at `17ec1e052` rebuilt the renderer source tree on every request. The [revised version](after.json) at `153623e47` verifies both its inputs and staged bytes before reuse, and optimizes the PNG encoder dependencies in this development build. It still calls Cargo and starts a fresh process. Each set includes 30 warm commands after one excluded warmup. The initial, focused and final PNG hashes agreed across both sets.

| Milliseconds | Before median | After median | Before p95 | After p95 |
| --- | ---: | ---: | ---: | ---: |
| CLI start to exit | 1,578 | 1,049 | 1,607 | 1,077 |
| Prepare sources | 454 | 21 | 487 | 22 |
| Cargo, unchanged | 286 | 300 | 303 | 313 |
| Rust main to first observation | 142 | 145 | 159 | 155 |
| Encode three PNGs and write | 140 | 16 | 143 | 17 |

Median wall time fell 33.5%. The first observation includes AppKit launch, initial layout and one synchronous readback. Stage times overlap the command total. The unchanged Cargo step became slightly slower. The comparison includes extra geometry checks and Cargo's executable report in the second version. It does not isolate each change.

## Editing a Rust example

The [edit series](edits.json) used a fresh temporary checkout and an empty Rust target directory with the host Cargo registry cache available. The first result took 35.74 s including 33.13 s in Cargo. The [driver](../../../scripts/measure-inspect-edits.py) then moved the orange stripe behind the slider preview between 58 and 61 pt. It wrote the next change immediately after each JSON result. All 30 saves changed the input and the final PNG. Each position returned a consistent pair of hashes. The original position matched the unchanged keyboard run.

| Milliseconds | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Write to JSON line with one final PNG | 1,932 | 2,155 | 2,183 |
| Incremental Cargo build | 1,169 | 1,231 | 1,234 |
| Rust main to first observation | 140 | 160 | 165 |
| Encode final PNG and write | 6 | 6 | 6 |

These samples include polling and debounce for this write pattern. They cover edits to the example, with the library and renderer unchanged. Editing a shader or the library can require a different build. p95 uses the 29th sorted observation of 30. These are development feedback times. Measuring presentation latency or comparing with SwiftUI requires a separate matched run without readback.

## Reproduce

Use the [native inspector setup](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) and run one command at a time. The edit driver removes its temporary workspace and Rust build when it exits.

```sh
mkdir -p target
python3 scripts/measure-inspect-macos.py > target/keyboard-times.json
python3 scripts/measure-inspect-edits.py > target/edit-times.json
```
