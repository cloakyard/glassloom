# Web table typography

The [measurements](measurements.csv) compare `glassloom-fc995dbf3881682e` and `glassloom-926cc25e8f85fcc7` on macOS 27.3.1 (26C91), Apple M2 Max. Chromium 161, Firefox 162 and WebKit 27.2 ran the [table test](../../../../site/scripts/test-table-type.mjs) in both reading directions. Each run used a 480 × 249 CSS px host with 10,000 rows. Compact runs used a light preference. Comfortable runs used a dark preference and touch emulation. The test changes the document root font size, dispatches keyboard events and scrolls programmatically.

The previous table kept its 12 px headings and 13 or 14 px labels at every root size. Updated text scales with the root. The grid measures one header to size all rows, retaining the 24 px compact and 44 px comfortable minimums.

| Density | Root size | Heading / label | Header / row height | Mounted rows |
| --- | ---: | ---: | ---: | ---: |
| Compact | 16 | 12 / 13 | 28 / 24 | 9 |
| Compact | 32 | 24 / 26 | 45 / 41 | 5 |
| Compact | 48 | 36 / 39 | 62 / 58 | 4 |
| Comfortable | 16 | 12 / 14 | 44 / 44 | 5 |
| Comfortable | 32 | 24 / 28 | 44 / 44 | 5 |
| Comfortable | 48 | 36 / 42 | 63 / 63 | 3 |

All 12 configurations kept the mixed Japanese and Arabic line inside the row and the short heading inside its column within 1 CSS px. Increasing the root to 32 and 48 px preserved the focused editor on the last fully visible row, its draft, selection and visibility. At 32 px, Page Down moved four rows and End reached the last row. The last row remained visible after restoring the 16 px root.

With focus outside the grid, doubling the root size kept row 100 at the top with at most half a pixel of drift from its half-row offset. Scrolling 24 rows forward and back at the new size caused 48 custom cell patches, one per entering row in both builds. This measures work on the scroll path. Frame delivery and input latency remain unmeasured.

The selected row uses white over `#0070f5`. Its computed sRGB contrast increased from 4.02∶1 over `#007aff` to 4.53∶1, clearing the [review target](../../../../site/design/contract.md). This calculation excludes antialiasing and custom cell colors.

## Reproduce

With the [Web dependencies](../../../../docs/integration.md#try-glassloom-03) and all three Playwright browsers installed, run from the repository root.

```sh
module=$(node ports/web/build.mjs target/table-type)
node site/scripts/test-table-type.mjs "target/table-type/$module"
```

Pass `--baseline` after a previous module directory to collect its measurements without applying the new assertions. Empty cells in the CSV are checks made at another size. Two runs of the updated package and one against source returned identical results.

Columns still truncate long single lines. Applications control column widths and custom editor styles. The [iPhone and iPad simulator sweep](../dense.csv) checks Apple Dynamic Type separately. The extracted combined package `glassloom-3e454388f47861bd` passed all 12 browser configurations again. This test leaves physical touch, screen readers, localized column sizing and native visual comparison open.
