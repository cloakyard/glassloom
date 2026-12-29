# Inspecting large interfaces from a coding agent

On a page with 4,004 nodes, a full tree request took **39–51 ms** at the median, down from 186–320 ms. The [Web inspector](../../../site/scripts/inspect/tree.mjs) now transfers the redacted snapshot in one JSON string. Playwright still carries the original object when JSON would change special values, including negative zero. Every request reads fresh geometry. No layout information survives an edit.

The [drive command](../../../site/scripts/inspect/drive.mjs) checks the target before input and again after mouse hover. A successful check needs only a point and a hit stack. It reads the target and ancestors, then collects the full tree after the action. If a blocker appears, the same browser task returns the original failed hit and the full diagnostic tree. An explicit verification still returns every node.

## Measurements

On December 29, 2026 we ran Node 26.15.1 on an M2 Max with macOS 27.3.1 (26C91), using headless Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1. The [script](../../../site/scripts/measure-inspect-tree.mjs) compared `a2bd12358` and the revised inspector on the same synthetic page at 390 × 844 CSS px and 2× scale. Each browser inspected a button with an anonymous child, followed by 36 or 1,000 four-node articles. The edge query checks ten points across the two targets and returns a full tree.

Each cell shows median milliseconds before and after the change. The [raw microseconds](round-trips.json) include all 30 paired trials after six warmup pairs per operation. Order alternated. All 18 medians and all 18 p95s fell. Other development checks ran concurrently.

| Engine | Nodes | Full tree | Tree and edges | Successful check before input |
| --- | ---: | ---: | ---: | ---: |
| Chromium | 148 | 7.47 → 1.95 | 7.26 → 1.91 | 7.11 → 0.59 |
| WebKit | 148 | 7.49 → 3.18 | 7.63 → 3.49 | 7.39 → 1.05 |
| Firefox | 148 | 12.88 → 4.44 | 16.13 → 5.30 | 12.80 → 2.27 |
| Chromium | 4,004 | 194.01 → 39.25 | 199.49 → 40.14 | 197.26 → 1.35 |
| WebKit | 4,004 | 185.95 → 50.49 | 197.86 → 55.60 | 187.58 → 1.98 |
| Firefox | 4,004 | 319.98 → 51.20 | 334.27 → 55.02 | 361.26 → 4.60 |

Every measured result matched the earlier tree, verification or successful hit and status. All 24 untimed failure reports matched, including duplicate aliases, missing targets, hidden and inert elements, covered controls and a target moved away from the requested point. The [Chromium tests](../../../site/scripts/test-inspect-tree.mjs) also cover modal behavior, a new hover blocker, exact numeric fallback and excluded private content.

Measurements cover a warm Playwright call through decoding on the host. They exclude browser launch, assertions, CLI output and rendering after input. No event is sent by a timed probe. Physical input latency and frame presentation remain unmeasured.

## Repeat

From the repository root with the site dependencies and Playwright browsers installed, run the following commands. Add `--failures-only` to the measurement command for a quick diagnostic check.

```sh
set -eu
mkdir -p target/inspect-baseline
for file in tree motion; do
    git show "a2bd12358:site/scripts/inspect/$file.mjs" > "target/inspect-baseline/$file.mjs"
done
node site/scripts/test-inspect-tree.mjs
node site/scripts/test-inspect-drive.mjs
node site/scripts/measure-inspect-tree.mjs target/inspect-baseline/tree.mjs > target/inspect-baseline/report.json
```
