# Rapid input on the Mac picker

Two clicks can arrive before a window draws another frame. When both landed on Mid, Glassloom sent two selection callbacks. When the second click returned to Near, it sent only the first callback and left Mid selected. If the second press was still down, the host’s first update could clear that press before the next paint.

The [picker](../../../crates/glassloom/src/picker.rs) now compares a mouse release with the latest requested choice, as it already did for touch. Rendering the requested value leaves a newer press in control. A host correction to another value, an unavailable choice, a changed label or Escape still cancels a stale press. The host can reject a change and the next click can request it again.

## What changed

[Thirteen replays](rapid.json) start on Near. The mouse tests deliver the first click on Mid and the next input before the inspector captures a new frame. The first paint and the final selection have separate checks. Each observed pair in the report gives the zero-based choice and cumulative callback count.

| Input | Earlier | Revised |
| --- | --- | --- |
| Click Mid twice | Two callbacks | One callback |
| Click Mid then Near | [Mid, one callback](mouse-queued-return-before-queued.png) | [Near, two callbacks](mouse-queued-return-after-queued.png) |
| Click Mid then hold Far | [No press on Far](mouse-queued-next-before-queued.png) | [Mid selected and Far pressed](mouse-queued-next-after-queued.png) |
| Release Far | [Mid retained](mouse-queued-next-before-release.png) | [Far selected once](mouse-queued-next-after-release.png) |
| Click Mid then drag Near to Far | Mid retained | Far selected once |
| Click Mid then hold Far and press Escape | Far lost its preview before Escape | Far kept its preview until Escape. The later release kept Mid |

The other eight cases passed in both builds. They cover host rejection, redirection and label replacement, keyboard repeats, reversal, further navigation and both orders of mixed mouse and keyboard input. GPUI can redraw before dispatching a key. A keyboard sequence can therefore span more than one paint.

The complete picker suite went from 59 to 64 passing scenarios out of 64. Each build ran 4,314 checks across 445 frames. The first change preserved all 390 PNGs from the existing 51 cases. The subsequent label measurement change preserved all 445 PNGs byte for byte. The report records aggregate SHA-256 digests over lines of `scenario:stage:png-sha256` sorted by scenario and stage, with one newline between entries.

On December 28, 2026 the [Mac inspector](../../../docs/agent-inspection.md#inspect-native-controls-on-macos) used a hidden Metal window at 360 × 200 pt and 2× with Light appearance on macOS 27.3.1 (26C91), Apple M2 Max. It simulated window activation and delivered GPUI mouse and keyboard events with standard motion, contrast and transparency. The baseline used the picker from `49150adb6` with the same added probes. The corrections are in `b1c5ea755` and `4971db9f4`.

The [SwiftUI reference](../picker-mac/README.md) covers tracking, keyboard selection and disabled choices. It still commits a held press after a posted Escape. Glassloom intentionally cancels. Physical input at these speeds, equivalent rapid SwiftUI sequences, assistive technology, Windows and Linux remain unverified.

## Measuring label width

The picker now asks GPUI for the glyph layout directly. It borrows each line and reuses one text run for all three choices. The prior measurement copied each line into an owned string and prepared decoration data that the picker discarded.

The [benchmark](width.rs) measured elapsed CPU work for one group of three labels in a hidden GPUI window using the Cargo development profile and rustc 1.101.0. Each pair alternated the order of the two implementations. After two warm-up pairs we timed 20 pairs of 2,000 passes per implementation and checked that widths agreed. These [results](width.csv) measure the width calculation alone. They exclude painting, presentation timing and end-to-end interaction latency. Release-mode speed remains unmeasured.

| Labels | Previous median | Revised median | Reduction |
| --- | ---: | ---: | ---: |
| Near, Mid and Far | 3,835 ns | 2,230 ns | 41.8% |
| Two lines per choice | 7,717 ns | 4,327 ns | 43.9% |
| Mixed scripts | 3,838 ns | 2,207 ns | 42.5% |

## Repeat

Run in a logged-in macOS session at the repository root. The first command captures all picker scenarios. The next two check the recorded results.

```sh
python3 scripts/inspect-macos.py suite native/range --jobs 3 --capture frames --json
python3 -m unittest scripts.test_inspect_macos.Inspection.test_picker_follow_up_before_paint
python3 scripts/verify-picker-interruptions.py
```

To repeat the CPU measurement after [preparing the renderer](../../../docs/integration.md), temporarily expose the benchmark as an example. The shell removes only its own link on exit.

```sh
(
  set -e
  source_file="$PWD/evidence/verification/picker-queued/width.rs"
  example=crates/glassloom/examples/picker_width.rs
  ln -s "$source_file" "$example"
  trap 'if [ "$(readlink "$example")" = "$source_file" ]; then unlink "$example"; fi' EXIT
  CARGO_TARGET_DIR="$PWD/target/inspect-rust" cargo run --quiet --locked -p glassloom \
    --example picker_width --config profile.dev.package.png.opt-level=2 \
    --config profile.dev.package.fdeflate.opt-level=2
)
```
