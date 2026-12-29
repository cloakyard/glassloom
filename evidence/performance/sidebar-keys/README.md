# Sidebar keyboard navigation and appearance

[GlassList](../../../crates/glassloom/src/list.rs) now remembers the selected line and each row’s parent line as it flattens the visible tree. Keyboard navigation used to scan the entire prefix to find a selected row, then scan again to find its parent. The display indices include section headings and are rebuilt after every edit. A collapsed or removed selection has no line. Identity still comes from the host’s row ID.

Cloning the state for a redraw or a selection change now shares the set of open folders. Disclosure copies the set only when a shared snapshot must change. Unhandled keys leave the snapshot untouched. The flattened representation also drops the empty child vector from each entry. AppKit still numbers rows independently of section headings.

## Measured CPU work

On December 29, 2026 an Apple M2 Max on macOS 27.3.1 (26C91) used Rust 1.101.0 for ARM64 with `-O`. Rebuilding a sidebar with 8,192 source rows and moving from its last child to the parent took **27–28% less CPU time**. The revised model ran faster in all 24 paired batches for this case. The values below are medians of twelve batch means, in microseconds per rebuild and key, with the extra AppKit indexing arrays enabled.

| Source rows | Request | [First](timing.csv), before → after (µs) | [Repeat](repeat.csv), before → after (µs) |
| ---: | --- | ---: | ---: |
| 32 | Select parent | 1.49 → 1.23 | 1.55 → 1.28 |
| 32 | Close last folder | 1.57 → 1.45 | 1.51 → 1.33 |
| 512 | Select parent | 13.51 → 9.88 | 13.16 → 10.12 |
| 8,192 | Move up in a flat list | 116.13 → 76.85 | 116.65 → 77.66 |
| 8,192 | Move up in an expanded tree | 215.24 → 166.02 | 213.03 → 182.08 |
| 8,192 | Select parent | 228.10 → 166.91 | 215.94 → 154.67 |
| 8,192 | Close last folder | 261.05 → 193.14 | 218.36 → 171.23 |

The two runs improved 414 of 432 paired rebuild batches. A small disclosure has a tradeoff. With 32 rows in an already prepared tree, closing a folder took 108 ns instead of 51 ns in the first run and 72 ns instead of 50 ns in the repeat. Updating a shared expansion set still allocates a copy. Both complete rebuild cases improved. Measurements with the AppKit arrays excluded improved 402 of 432 rebuild batches in the [first](plain-timing.csv) and [second](plain-repeat.csv) runs. These ran on the same Mac. No Windows or Linux timing claim follows.

The [fixture](compare.rs) compares the state, row types, projection and navigation code from `6b78c47cf` and `eadea536f`. It uses borrowed labels and four floating-point components for the color. Before each capture it checks 16 tree and section layouts × 256 expansion masks × ten selections × five keys. Both versions agreed on all 204,800 requests, including 88,320 handled keys. Checks cover moved descendants, missing selections, header positions, rendered metadata, selected display slots, preserved expansion state and, where present, AppKit indices and stable IDs.

The timing workload has four sections and three headings. Each expanded branch has seven children. The dispatch measurement sends the same synthetic input to a prepared model. Rebuild includes cloning and comparing host state, making source rows, flattening, dispatching and dropping the temporary data. The driver alternates order for two warmups and twelve measured pairs per case. Machine load varied during these runs. The benchmark excludes GPUI layout, native accessibility calls, GPU work and physical presentation.

## Mac sidebar colors and actions

A fresh 2× capture on the same Mac exposed a shift in SwiftUI’s neutral fills. The [earlier warm sample](../../verification/outline-menu/README.md#sidebar-appearance) matched the previous renderer. The new neutral sample differed from that renderer by up to six sRGB levels. Repeating the first two SwiftUI steps with a separate [black, white, blue or red test window](appearance/backdrop) behind the fixture gave the same three samples in each appearance. We have not identified the cause of the change.

The revised standard Mac palette fits both sets of measurements within three levels per channel. The active system accent, custom accents, reduced transparency and other platforms keep their existing paths. This is still a fixed approximation. Against the [oldest Light background](../../interaction/sidebar/appearance-repeat/results.json) of (223, 223, 224), the red channel differs by four.

| Fill | Previous Glassloom | Current SwiftUI | Revised Glassloom |
| --- | --- | --- | --- |
| Light background | [230, 229, 228](appearance/before/light/initial.png) | [224, 224, 225](appearance/sidebar/light/swiftui/initial.png) | [227, 226, 226](appearance/sidebar/light/gpui/initial.png) |
| Light inactive | 208, 207, 206 | 203, 203, 204 | 205, 205, 205 |
| Dark background | [75, 74, 74](appearance/before/dark/initial.png) | [69, 69, 70](appearance/sidebar/dark/swiftui/initial.png) | [72, 72, 72](appearance/sidebar/dark/gpui/initial.png) |
| Dark inactive | 101, 100, 100 | 95, 95, 96 | 98, 98, 98 |

All [40 paired states](appearance/sidebar/results.json) passed, including four hidden selections per appearance. The largest header center and badge edge errors were 0.25 pt and 0.5 pt. Both active selection colors matched exactly. The fixture dispatched local pointer and arrow events and edited the model. Standard motion, transparency and contrast were enabled. The [short sidebar](appearance/navigation/sidebar) also passed 38 steps with 26 AppKit actions and 308 row observations, including 116 offscreen. No physical keys or screen reader speech were measured.

The [sidebar grader](../../../scripts/verify-sidebar.py) previously treated a single (255, 0, 0, 1) corner pixel at device coordinate (1, 748) as an orphaned red marker. That pixel covers only 1/255 of its background. Metal captures now composite onto black before detecting markers. The [test](../../../scripts/test_sidebar.py) also checks an adjacent opaque red pixel remains detectable.

## Reproduce

Run from the repository root. The first command grades both archived timing pairs. The second requires Pillow and NumPy and verifies the saved sidebar and AppKit captures. New timing runs use the local checkout and need the baseline available in Git history.

```sh
python3 evidence/performance/sidebar-keys/run.py
python3 evidence/performance/sidebar-keys/check.py
out=$(mktemp -d)
python3 evidence/performance/sidebar-keys/run.py --capture "$out/timing.csv"
python3 evidence/performance/sidebar-keys/run.py --plain --capture "$out/plain.csv"
cargo test --locked -p glassloom --lib -- list::tests outline_access::tests
PYTHONPATH=scripts python3 -m unittest test_sidebar test_outlines test_collections
```

For a fresh active-window comparison run `scripts/compare-sidebar` on a 2× Mac. For the short window pass `--navigate-sidebar <empty-directory> light` or `dark` to the same probe. The [SwiftUI reference](../../../reference/interaction/SidebarReference.swift) used the first two [steps](../../../reference/interaction/sidebar.steps) for the extra backdrop checks. Place a borderless window 120 pt beyond each edge before ordering the reference window in front. Use black, white, sRGB (0.1, 0.22, 0.32) and sRGB (0.95, 0.16, 0.09) in turn.
