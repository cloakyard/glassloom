# Looking up a Web control from a coding agent

On a 4,004-node page, median round-trip time for a handle or point probe fell **43–55%** in the [repeat](repeat.json). Each request used the same running browser and returned the same live control or hit result. The [inspector](../../../site/scripts/inspect/tree.mjs) now considers only elements that can supply an alias when resolving a name. For anonymous IDs it reads DOM order on demand. No index survives a page edit. Full tree and verification calls still describe every element.

## Skipping private IDs

A [second change](../../../site/scripts/inspect/tree.mjs) uses the browser's ID index to check which built-in control names exist. The inspector requests those names, explicit handles and Search controls together, preserving duplicate detection and DOM order. Elements with unrelated IDs stay in the full tree. A direct probe still returns the real hit stack, including anonymous blockers.

On the same 4,004-node workload, all nine medians fell in both the [first](index-first.json) and [repeat](index-repeat.json) comparison with `4bae1191e`, which already includes modal handling. These are separate paired runs, each with six warmup pairs followed by 30 alternating measurements. The table gives the repeat in microseconds on the same Mac and browser versions. Other validation work was active.

| Browser | Handle median | Named probe median | Anonymous probe median |
| --- | ---: | ---: | ---: |
| Chromium | 1,188 → 952.5 | 1,048.5 → 822 | 994 → 754.5 |
| WebKit | 1,445 → 1,047.5 | 1,543 → 1,204.5 | 1,577 → 1,182 |
| Firefox | 1,987 → 1,271.5 | 2,276.5 → 1,576 | 2,278 → 1,692 |

Median lookup time fell 19.8–36.0% in the repeat. Firefox handle p95 rose from 3,472 to 6,331 µs in that run. The other eight p95 values fell. This measures browser automation round trips on a page dominated by private IDs. Full snapshots, dense groups of named controls and frame presentation have different costs.

To repeat the newer comparison, use the same command below with `4bae1191e` as the baseline revision.

## Warm measurements

| Browser | Operation | Median µs, before → after | p95 µs, before → after |
| --- | --- | ---: | ---: |
| Chromium 161 | Named handle | 2,074 → 1,003.5 | 2,245 → 1,151 |
| Chromium 161 | Named button probe | 1,930 → 924 | 2,083 → 1,008 |
| Chromium 161 | Anonymous child probe | 1,911 → 869 | 2,003 → 987 |
| WebKit 27.2 | Named handle | 2,566 → 1,183.5 | 3,241 → 2,134 |
| WebKit 27.2 | Named button probe | 2,599 → 1,265 | 2,771 → 1,471 |
| WebKit 27.2 | Anonymous child probe | 2,621 → 1,304 | 2,971 → 1,907 |
| Firefox 162 | Named handle | 3,669.5 → 1,814.5 | 4,104 → 2,049 |
| Firefox 162 | Named button probe | 3,840.5 → 2,176.5 | 6,443 → 2,470 |
| Firefox 162 | Anonymous child probe | 3,868 → 2,142 | 6,562 → 2,474 |

The [first run](first.json) overlapped a stalled test process. Its medians also fell in all nine cases, but WebKit handle p95 rose from 5,642 to 6,734 µs. The table uses the repeat after stopping that process. Each measurement used six warmup pairs and 30 measured pairs with alternating order, including the Playwright call and handle disposal or result comparison. The host was an M2 Max on macOS 27.3.1 (26C91) with Node 26.15.1.

The [benchmark](../../../site/scripts/measure-target-lookup.mjs) uses a synthetic 390 × 844 CSS pixel viewport at 2×. It probes the center of a button and its anonymous child above 1,000 articles with private IDs. Neither call sends input. The timings exclude launch, screenshots, full-tree requests, physical touch and display latency. Costs can vary with the number of aliases, DOM position and hit stack.

The [tree tests](../../../site/scripts/test-inspect-tree.mjs) compare target identity and complete hit results before and after removing an anonymous blocker, resolving duplicate aliases and inserting a new first child. All seven tree tests and six [drive tests](../../../site/scripts/test-inspect-drive.mjs) passed in Chromium, including synthetic taps and Aperture pointer reversal.

## Checking control edges

On December 29, 2026, the [Web inspector](../../../docs/agent-protocol.md#check-the-edges-of-a-control) checked Aperture on macOS 27.3.1 (26C91), M2 Max, Node 26.15.1 and headless Chromium 161.0.8219.4. We used software WebGL 2 and WebGPU, 2× capture, light and dark browser settings and three viewports (390 × 844, 820 × 1180 and 1280 × 800 CSS px). In all 12 initial layouts the same 14 controls passed all 70 points, including the two ends of each selector and all four sides of the circular lens. The light and dark settings produced identical PNG hashes for each renderer and viewport. These 840 browser hit tests sent no input and do not measure physical touch or optical fidelity.

The [regression test](../../../site/scripts/test-inspect-tree.mjs) covers a scaled capsule behind a transparent 8 px strip, another button inside a clipped wrapper and a third extending past the viewport. All three centers passed. Their right edges correctly returned `intercepted`, `clipped` and `outside-viewport`. A Playwright mouse click at the first failed point reached the overlay. After the fix, the same click reached the button and all 15 points passed.

The [warm comparison](edges.json) used the phone layout, light setting and WebGL 2. We compared the same hit stacks across 30 rounds after six warmups. Each round alternated the order of the individual probes and the center check with the edge check between them. The individual probes received the coordinates in advance. The two batched calls also returned the 148-node tree. The measurements cover Playwright calls and data transfer. They exclude browser startup, packaging, CLI checks, screenshots and rendering latency.

| Query | Median ms | p95 ms |
| --- | ---: | ---: |
| 14 centers and tree | 9.30 | 10.49 |
| 70 points and tree in one call | 10.77 | 12.21 |
| 70 individual point probes | 43.91 | 49.98 |

Run `node site/scripts/measure-target-edges.mjs` at the repository root to repeat the comparison. To verify all 14 controls, run the following command. Repeat with `--renderer webgpu`, `--appearance dark` and the other two viewport sizes.

```sh
node site/scripts/inspect.mjs verify app/aperture --edges --renderer webgl \
  --viewport 390x844 --appearance light --scale 2 \
  --target aperture.reset --target aperture.adjust --target aperture.expand \
  --target aperture.sample --target aperture.play \
  --target aperture.scene-1 --target aperture.scene-2 --target aperture.scene-3 \
  --target aperture.clear --target aperture.regular --target aperture.frosted \
  --target aperture.circle --target aperture.tile --target aperture.capsule
```

## Repeat locally

From the repository root, with the site dependencies and Playwright browsers installed, run the following commands.

```sh
set -eu
mkdir -p target/target-lookup
git show 1f2e547ce:site/scripts/inspect/tree.mjs > target/target-lookup/before.mjs
node site/scripts/test-inspect-tree.mjs
node site/scripts/test-inspect-drive.mjs
node site/scripts/measure-target-lookup.mjs target/target-lookup/before.mjs > target/target-lookup/results.json
```
