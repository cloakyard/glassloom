# Dark appearance on the wide Search bar

**The lowest measured contrast rose from 3.10 to 4.61** for the selected Guide label. Both readings came from the white backdrop. In the revised package, WebGPU and WebGL 2 produced the same sampled RGB pairs in all 35 comparisons.

Chromium 161.0.8219.4 ran on an Apple M2 Max with macOS 27.3.1 on December 28, 2026. Playwright supplied touch and text input at 820 × 1180 CSS px and 2× scale. The [probe](../../../../../site/scripts/measure-search-contrast.mjs) opens the packaged Coastline page in dark appearance. Six flat backdrops replace its landscape painter in memory.

| Backdrop | Earlier Guide | Gray trial | Interim | Revised Guide | Revised unselected labels, magnifier and typed text |
| --- | ---: | ---: | ---: | ---: | ---: |
| Coastline landscape | 6.72 | 3.87 | 7.22 | 7.42 | 9.11 |
| Blue #1A5980 | 5.12 | 3.05 | 6.21 | 6.39 | 7.71 |
| Gray #777777 | 4.38 | 2.62 | 5.52 | 5.67 | 6.81 |
| Sand #E6CC99 | 3.32 | 2.05 | 4.64 | 4.77 | 5.67 |
| Plum #301C45 | 6.82 | 3.90 | 7.25 | 7.46 | 9.23 |
| Black | 8.80 | 4.98 | 8.40 | 8.63 | 10.88 |
| White | 3.10 | 1.94 | 4.48 | 4.61 | 5.41 |

The [earlier package](before-webgpu.json) used a blue wash. A [lighter gray wash](gray-webgpu.json) reduced contrast on every backdrop. The [interim treatment](interim-webgpu.json) used #454545AD on the rail and field, #FFFFFF12 for the selection and #DCFBFF for its label. The [revised package](release-webgpu.json) changed the label to #E5FDFF. Unselected landscape text still lost contrast compared with the earlier package, from 11.86 to 9.11. The three later trials share a renderer module. Their HTML digests distinguish the styles.

WebGL 2 receipts are available for the [earlier package](before-webgl.json), [gray wash](gray-webgl.json), [interim treatment](interim-webgl.json) and [revised package](release-webgl.json).

## Measurement and limits

Each ratio compares the relative luminance of the ink and nearby plate, adding 0.05 to both before division. The probe samples the median of the 21 brightest pixels inside each label or symbol and the median in a 20 × 2 CSS px strip centered 12 px below it. It measures Guide, Route and Saved at rest, the detached magnifier after tapping Search, then “Lake” in the expanded field. The last column combines four equal readings on each backdrop.

These settled samples do not establish accessibility conformance or native parity. They leave moving text, placeholders, varied photographs, phone layouts, other browsers and physical input open.

See the [phone comparison](phone/README.md) for placeholder text, selected tabs and held Search, Back and Close icons in both appearances.

Run from the repository root with the site dependencies, Playwright Chromium and a hardware GPU.

```sh
node site/scripts/measure-search-contrast.mjs "$GLASSLOOM_WEB_PACKAGE"
node site/scripts/measure-search-contrast.mjs "$GLASSLOOM_WEB_PACKAGE" --webgl
```
