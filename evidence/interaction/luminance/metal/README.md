# Desktop label contrast on Metal

**All 9,940 cases with representative background colors met 4.5∶1 at every fully covered text pixel.** The weakest uniform case measured 4.5422∶1 and the weakest split measured 4.5869∶1. Two captures produced identical [summaries](contrast.json). Follow the [desktop example](../../../../docs/integration.md#choose-label-contrast-on-desktop) to apply the returned surface and text color together.

| Background and method | Cases | Below 4.5∶1 | Minimum |
| --- | ---: | ---: | ---: |
| Uniform, one color | 5,320 | 0 | 4.5422 |
| Uniform, one color with requested backing | 680 | 0 | 4.5854 |
| Split, both colors | 2,700 | 0 | 4.5869 |
| Opaque fallback | 1,240 | 0 | 8.1911 |
| Uniform comparison, appearance alone | 5,320 | 1,388 | 1.0000 |
| Split comparison, only the left color supplied | 2,700 | 618 | 1.0000 |

The last two rows are controls. The appearance-based API chooses one foreground for a translucent surface in each appearance. A single color hint only describes one side of a split. With both colors supplied, Glassloom can raise the content backing and select the stronger foreground. Saturated colors can blur to a darker midtone, so the estimate also considers channel bounds. The extra margin on mixed and partially backed fields allows for differences between the estimate and the actual rim.

## Reproduce

Use the [native inspection prerequisites](../../../../docs/agent-inspection.md#inspect-native-controls-on-macos) and NumPy. Run the following from the repository root with a fresh output path.

```sh
python3 scripts/check-metal-luminance.py target/luma/run
```

The [runner](../../../../scripts/check-metal-luminance.py) uses the inspector’s private GPUI workspace. Its [helper](../../../../reference/luminance-metal.m) sets appearance only in the test app. The runner keeps sample PNGs, frame metadata and the report. Add `--keep` to retain about 580 MiB of raw label regions at 2× for `--grade-only`. Add `--quick` to omit the extended grayscale sweep.

## Method and limits

A hidden GPUI window rendered the [fixture](../../../../reference/luminance-metal.rs) at 2× on Apple M2 Max, macOS 27.3.1 (26C91). Each 160 × 48 pt capsule used the default profile and 17 pt semibold “Glass” centered on the face. The harness rendered light and dark appearances, simulated active and inactive windows and strengths 0, 0.25, 0.5, 0.75 and 1. The uniform sweep covered all 256 grayscale values plus ten colors. For 17 selected solids and nine pairs at five offsets, the run also checked 35% and full backing and opaque fallback. Three pairs were held out while selecting the contrast margin.

The three cells show the resolved surface without text, the same surface with its chosen text and the original surface with appearance-based text. The grader intersects white-on-dark and black-on-light glyph masks, confirms the actual ink at all 664 fully covered pixels and compares it with the same positions on the blank surface using linearized sRGB relative luminance. The appearance comparison uses only uniform fields without backing. Each split comparison uses an independent blank with its own backing.

These stationary samples exclude antialiased edges, unrepresented colors, animation, high contrast, Reduce Transparency, custom calibrations, grouped surfaces and physical input. The desktop API receives colors from the caller. It cannot detect an unreported background change. Windows and Linux require separate renderer checks.
