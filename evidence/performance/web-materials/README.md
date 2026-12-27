# Preparing Web glass materials

Both WebGL and WebGPU use [the same layer planner](../../../ports/web/glass.mjs).
Revision `f1e230227` reads [fixed profile keys](../../../ports/web/profiles.mjs)
and fills one 28-float block directly for each lens. It removes the
intermediate number array and per-lens key construction. Each draw still
reads the current appearance, and retained layers keep independent storage.

The [first session](first.json) and [repeat](repeat.json) ran on an
Apple M2 Max with macOS 27.3.1 (26C91) on December 27, 2026. The
[headless comparison](../../../site/scripts/test-material-preparation.mjs)
used Node 26.15.1 and Playwright 1.66.1. Values are median elapsed
milliseconds for **64,512 lenses** prepared by each revision.

| Engine | Layers per plan | `c42ee5a58` | `f1e230227` | Time saved |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 1 | 40.45 | 37.30 | 7.8% |
| Chromium 161.0.8219.4 | 24 | 40.50 | 36.40 | 10.1% |
| Firefox 162.0.1 | 1 | 53.50 | 36.00 | 32.7% |
| Firefox 162.0.1 | 24 | 54.00 | 36.00 | 33.3% |
| WebKit 27.2 | 1 | 34.00 | 21.50 | 36.8% |
| WebKit 27.2 | 24 | 37.50 | 21.00 | 44.0% |

The single-lens case moves a slider. The dense case prepares 2,688
stacks of sliders, switches, buttons, menus, surfaces, circular groups,
pull sheets and standard materials. Both cycle through 64 synthetic
scenes at 2× with changing geometry, lift and appearance. The timer
covers `prepareLayers` and reading one rotating uniform element and the
sampling width per lens. The 24-layer savings work out to roughly
1.5–6.7 microseconds per plan. DOM layout, canvas uploads, GPU execution,
presentation and input latency are outside this measurement.

Each session launched a fresh browser per engine, warmed each workload
with two pairs and measured eight more, alternating which module ran
first. The table pools 16 measurements per revision per row. The updated
path took less time in all 96 pairs, 48 in each order. Every pair had
the same accumulated result. Separate comparisons in each browser matched
192 complete plans and all 3,136 packed uniform blocks, including the
sign of zero. They also checked live profile edits, getter order,
independent snapshots and validation errors.

## Reproduce

Use the checkout at `f1e230227` with the baseline commit available,
the site's dependencies and all three Playwright browsers installed.
From the repository root, run the following twice with different output
paths. Omit `--time` for parity checks alone.

```sh
node site/scripts/test-material-preparation.mjs c42ee5a58 --time > /tmp/web-materials.json
```

Each receipt records both sets of source hashes, browser versions, raw
pairs, checksums and per-session medians. Pool the two sets of eight
`beforeMs` and `afterMs` readings separately for each engine and layer
count. Time saved is one minus the ratio of the new median to the old.

## Packaged build

The [consumer receipt](../../web/consumer.json) now records `glassloom-96ffc8cb99fc4e87`. Compared with the preceding receipt at `c42ee5a58`, only the version changed. On the same Mac, two invocations of `python3 scripts/package-web` produced identical 0.3 development ZIPs with SHA-256 `7deebe3dedbe52cab9de40c29f1858ba3049ad24fb6bdaab7def018da3cb319e`. All 80 checksums in the extracted archive passed.

The extracted JavaScript modules and assets matched the source build. With `GLASSLOOM_WEB_PACKAGE` pointing to the extracted `glassloom-web` folder, all three engines reproduced the [original](../../interaction/apple-27/slider-returns-0.3/web/initial.txt), [repeat](../../interaction/apple-27/slider-returns-0.3/web/repeat.txt) and [re-grip](../../interaction/apple-27/slider-retaps/web.txt) reports exactly apart from the module version. The [React starter](../../../ports/web/README.md#try-the-react-editor) built from the ZIP. The [React tests](../../../site/scripts/test-react-consumer.mjs) passed the 26, 22 and 13 item catalog checks, with WebGPU and WebGL 2 exercised in Chromium and solid output in all three browsers.
