# Slider pickup and release in mobile WebKit

Across two runs in new iPhone 17 and iPad (A16) simulators, the packaged Web slider matched the [Rust control](../../../../scripts/compare-slider-scrubbing.rs) within **0.00002 pt** on 348 drag changes and 16 landings. Each drag committed once. Each simulator ran alone on the M2 Max with iOS or iPadOS 27.3 and both virtual machines stopped.

| Trace | CSS viewport | Scale | Changes before release | Largest landing error in pt |
| --- | --- | ---: | ---: | ---: |
| [iPhone](iPhone-17.json) | 402 × 874 | 3 | 87 | 0.00001943 |
| [iPhone repeat](repeat/iPhone-17.json) | 402 × 874 | 3 | 88 | 0.00001259 |
| [iPad](iPad-A16.json) | 820 × 1180 | 2 | 85 | < 0.00000001 |
| [iPad repeat](repeat/iPad-A16.json) | 820 × 1180 | 2 | 88 | < 0.00000001 |

## What the two clocks measure

[XCUIAutomation](../../../../reference/search-web/SliderProjectionTests.swift) pressed the thumb at 25% for 300 ms, dragged toward 75% and held for 500 ms before lifting. The [page](../../../../reference/search-web/SliderProjection.html) mounted the packaged slider with both precise and settle policies in left-to-right and right-to-left layouts. The 252 pt rail stayed centered. The browser delivered trusted touch events on its normal clock. Positions after pickup vary with device width and the timing of the last moves.

The [grader](../../../../scripts/check-slider-projection.mjs) mirrors the right-to-left coordinates and sends each delivered position and timestamp to Rust. It compares the changed binding values through lift and the landing after the 450 ms release. It requires one change event and zero cancellations. The touch runs do not compare the intermediate animation frames or measure physical input latency.

An isolated 768 × 1024 frame on each device also ran the [desktop test matrix](../README.md#delayed-delivery-after-a-fast-drag) with synthetic pointer events and a virtual clock. Each run passed 40 release paths, 18 interrupted releases with a new grip and 208 delayed deliveries. The virtual results repeated exactly on each device. The 600 ms delays are synthetic. They exercise recovery without stalling the simulator.

## Compare a new Web build

The [package replay](packaged-replay.json) sends the recorded touch coordinates and clocks through a fresh slider in each desktop browser at the original viewport width. Chromium, Firefox and WebKit each matched all 348 recorded changes. At 0, 50, 100, 250, 449 and 450 ms after lift, all three matched Rust on editing state and stayed within 0.00002 pt of its position. This replay uses generated events and a virtual clock. It can run in CI without Xcode.

With Playwright and its browsers installed, pass the inner module directory that contains `slider.mjs`.

```sh
node scripts/check-slider-projection.mjs /path/to/glassloom-web/glassloom-253304f501b38f03 --webkit-traces
```

## Reproduce

The [preview package](../../../performance/control-usage/README.md#web) used module `glassloom-253304f501b38f03`. To check the saved captures, run this from the checkout with Python, Node and Rust available.

```sh
python3 scripts/check-webkit-slider --check-recorded
```

To collect new traces, install the 27.3 simulator runtime and XcodeGen. Extract the preview ZIP and pass its inner directory with the checksum manifest. Choose a new output directory for each run.

```sh
python3 scripts/check-webkit-slider /path/to/glassloom-web target/webkit-slider
```

The runner verifies the package, serves it on the loopback interface and boots, shuts down and deletes one temporary simulator at a time. The output contains Xcode logs, raw page events and the two JSON reports.
