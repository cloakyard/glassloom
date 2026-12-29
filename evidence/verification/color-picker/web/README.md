# Web color picker

The [exported picker](../../../../ports/web/README.md#anchor-a-panel-and-edit-a-color) now uses Glassloom sliders for all four channels and Glassloom buttons for Cancel and Done. It finishes the current edit before opening another picker from the returning focus event. At larger text sizes, channel names and values share a line above a full-width slider.

## Results

The [replay](../../../../site/scripts/test-color-picker.mjs) ran on December 29, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91). Headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 each ran in light and dark mode at 1×. Each module has six desktop, six phone and six tablet records. The current module came from the extracted Web preview.

| Measurement | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Red channel restored in the live preview when Cancel immediately reopens | 255 | 34 |
| Red channel committed when Done immediately reopens | 34 | 255 |
| RGB-only initial preview replaced by host, obsolete editor closed | 0/6 | 6/6 |
| Slider input width, 402 × 874 viewport | 234 px | 234 px |
| Slider input width, 264 px pane at 200% text | 28 px | 218 px |
| Largest sRGB sample error in byte values | 0 | 0 |

**SwiftUI comparison.** The [native reference](../../../../reference/interaction/PalettePopover.swift) used macOS 26.7.3 (25G342), Reduce Transparency and a 760 × 540 pt window at 1×. A synthetic mouse click opened the system picker. The recorder confirmed its opacity control was available and assigned sRGB colors to the panel programmatically. The Web replay opened the picker by mouse, moved Red to its maximum with End, tabbed through the channels, set Opacity to 128 and pressed Home for zero. It checked those values and the initial color against the [light](../../../interaction/palette/swiftui/light/frames.json) and [dark](../../../interaction/palette/swiftui/dark/frames.json) captures.

Each state uses the same 30 × 20 px regions of the host swatch over white and black. Each engine decodes both PNGs before comparing every byte. All 28,800 pixels matched across six desktop profiles and four states. The guard allows one code value of error. This comparison covers the swatch and channel values. The system panel and Glassloom editor have different layouts.

**Editing.** In every desktop profile Escape rolled back the preview and returned focus. Reopening from focus previously lost an in-progress save or left the canceled preview visible. Another case replaces the value from the first RGB-only preview. The new draft must close immediately. The next session exposes three sliders, Cancel restores the original alpha of 120 and Done with Space commits alpha 255.

**Layout.** The tablet viewport is 820 × 1180 with a centered 264 px boundary, right-to-left direction and a 200% root font. In all twelve touch profiles each of the four sliders and both buttons measured at least 44 × 44 CSS px. No panel overflowed horizontally. The idle probe observed zero DOM mutations inside each open panel over twelve animation frames after settling.

| Chromium captures | Light | Dark |
| --- | --- | --- |
| Phone | [Before](before/402-light.png) · [After](after/402-light.png) | [Before](before/402-dark.png) · [After](after/402-dark.png) |
| Tablet pane | [Before](before/820-light.png) · [After](after/820-light.png) | [Before](before/820-dark.png) · [After](after/820-dark.png) |

**Interaction.** All twelve current touch profiles combine an emulated tap with mouse drags past both ends of the track. They check cancellation by outside tap without clicking through, Space held across a new session, reduced-motion opening and rollback if the trigger disappears. Chromium additionally checks the accessibility tree for four named sliders with their current values and maximum. Browser-routed touch drags exercise thumb lift, reversal, cancellation, a second grip and host replacement before release. Interrupting a held Done button must leave the dialog open.

See also the [popover attachment checks](../../popover-attachment/README.md) and [Tint studio](../../../interaction/palette/README.md). Native time-matched motion, physical touch and trackpad input, screen reader speech, wide-gamut editing, live background refraction and display latency remain unmeasured here.

## Replay

With the site dependencies and Playwright browsers installed, run from the repository root.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/web"
node site/scripts/test-color-picker.mjs "$out/web" --frames "$out/frames" > "$out/after.jsonl"
```

An extracted preview directory containing a single versioned module also works. To reproduce the earlier failures, build the Web directory from revision `9f2857bf7` in a separate worktree and pass that directory to the current replay with `--baseline`. This mode checks the previous failure signatures and skips interactions that require the shared controls.
