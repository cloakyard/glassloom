# Library return and interrupted edits

The 0.3 package `glassloom-82a5cb5a78027f1e` passed the [Library return](../../site/scripts/test-library-consumer.mjs), [Field Notes integrity](../../site/scripts/test-editor-consumer.mjs) and [React editor](../../site/scripts/test-react-consumer.mjs) checks on macOS 27.3.1. Playwright drove headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 with keyboard, mouse and synthetic pen input. The [SwiftUI observations](../interaction/library-settings-return/results.json) on macOS 27.2.1 establish the keyboard behavior after returning to filtered results. The browser uses a modal in one tab.

## What changed

| Reproduction | Before | After in all three engines |
| --- | --- | --- |
| Filter to `p`, select Pine, focus search, open Settings with Control+comma, close with Escape and type `z` | The key edited the filter and hid Pine. | The list regained focus. The query stayed `p` with one result and Pine selected. |
| Type `45.` in Title size, select the digits backward and drag the paired slider | Blur committed 45. The first drag never previewed a new value and Undo was already enabled. | The drag previewed 57 in the original 1280 × 844 reproduction. Escape restored `45.`, the backward selection at offsets 0–2 and the empty history. |
| Disable the focused number field, make its panel inert or press Up in an ARIA-disabled group | Forced blur committed 45, or Up committed 46. | The text, selection and history survived. The disabled group also rejected Enter, typing and Reset. |

The initial keyboard and grip reproductions used `glassloom-64e6fbbd5caeb8aa`. The disabled-field defect was isolated separately with `glassloom-ed5617ad3691f041`.

The Library test also checks that resizing preserves a backward selection in Profile. A pen drag previews 100% strength. Resizing cancels it to 50%, even after a late release. Opening Settings from the list or its button restores that control. The profile change to Atlas survives each return.

Both editors exercise Escape, disabling and reenabling the slider during a drag, and resizing from 1080 × 820 to 390 × 844. A fresh drag then adds exactly one undo entry. Additional keyboard probes in Field Notes confirmed that Tab commits a valid draft on normal focus transfer. Escape during a drag restored the preview to 45 and the next Right Arrow advanced to 46.

## Renderer recovery

In Chromium the React editor ran with software WebGPU, WebGL 2 and solid controls. While search was open, the test destroyed the WebGPU device or requested WebGL context loss and restoration. After recovery and a resize, the original search input retained `color` and backward selection 1–4. Escape returned focus to the original Exposure input with `1.`, backward selection 0–2 and Undo disabled. Firefox and WebKit exercised the same focus path with solid controls.

## Extracted package

On December 27, 2026 the standalone checks reproduced the [consumer report](consumer.json) with module `glassloom-82a5cb5a78027f1e`. The development ZIP had SHA-256 `99d3394625dcd39f42fc609c3576061fea4f50cd6f7ba9bd673df894e0a3ea0a`. After extraction the standalone and React tests passed a second time in all three engines. The standalone test verifies the extracted manifest and compares the application bytes with a fresh build.

## Repeat

With the site's locked dependencies and Playwright browsers installed, run from the repository root.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/app"
GLASSLOOM_WEB_PACKAGE="$out/app" node site/scripts/test-react-consumer.mjs
node site/scripts/test-web-consumer.mjs
```

These checks use local package builds. They leave physical input, assistive speech, optical fidelity, hardware faults and hardware rendering unverified.
