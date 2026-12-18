# Menus over textured backgrounds

[Striped host](workbench/light-stripes-open.png) · [Photograph](workbench/dark-coffee-open.png) · [Saturation at zero](workbench/dark-coffee-muted-open.png) · [Integration](../../../../docs/integration.md#add-a-glass-menu)

The [panel renderer](../../../../crates/glassloom/src/menu/surface.rs) applies one material to the root, submenus and the always-visible workbench sample. The preview has no commands, so the pattern remains visible across the whole surface. The adjacent menu uses the same profile and has real commands and submenus.

## Opaque Mac comparison

Two macOS 26.7.3 Metal runs used a 1× display with Reduce Transparency and Reduce Motion on, Keyboard Navigation and Increase Contrast off. The [first](https://github.com/cloakyard/glassloom/actions/runs/49057005815) used a neutral solid fallback over textures. The [second](https://github.com/cloakyard/glassloom/actions/runs/49057528638) used the mean encoded sRGB color of the source image in the 157 × 165 pt panel area. The trigger has its own solid teal host. Each SwiftUI frame was identical across the two runs.

Mean absolute error in 8-bit RGB, from the [baseline](macos/before/results.json) and the [repeat](macos/after/results.json). The face measurement uses a 12 × 114 pt strip clear of commands and chevrons. The rounded panel includes the text. Lower is closer to SwiftUI.

| Host | Appearance | Face before | Face after | Panel before | Panel after |
| --- | --- | ---: | ---: | ---: | ---: |
| Stripes | Light | 0 | 0 | 5.089 | 5.089 |
| Stripes + 7 pt | Light | 0 | 0 | 5.097 | 5.097 |
| Coffee | Light | 7.371 | 0.859 | 11.479 | 5.928 |
| Text | Light | 0.667 | 0.333 | 5.642 | 5.348 |
| Stripes | Dark | 0 | 0 | 5.110 | 5.110 |
| Stripes + 7 pt | Dark | 0 | 0 | 5.104 | 5.104 |
| Coffee | Dark | 11.795 | 1.128 | 15.508 | 5.987 |
| Text | Dark | 0.667 | 0.333 | 5.663 | 5.357 |

The [source crop](../../../../crates/glassloom/examples/calibration/menu_texture.rs) comes from the example’s own decoded image. The cached mean is independent of any SwiftUI capture and requires no window readback. The existing solid color model is unchanged. A single average cannot reproduce every local color variation. In particular, nested panels inherit that hint even when they open over a different part of the image.

Both applications showed zero face response to a 7 pt stripe shift with transparency reduced. Each Escape restored the closed texture. Both returned to the initial stripe panel exactly. The [grader](../../../../scripts/verify-menu-textures.py) records source downsampling, the outer 2 pt rim, corners and panel separately. The maximum source error on this 1× host was 5.01 levels for SwiftUI and 0.25 for GPUI. Desktop shadows are outside the panel grade.

## Live Linux comparison

The [X11 workbench](workbench/results.json) covers 26 pairs at each combination of 1× or 2× and light or dark. Each pair contains the 157 pt material sample and the interactive menu, which measures 164 pt on this host. Across the two scales and appearances, the clear strip of each sample differed from the matching strip of the real menu by less than 3 levels on average for each scene.

The following measurements compare an edit with the default profile. They measure how much each setting changes the rendering. Each row shows the range of mean absolute RGB changes across four windows, rounded to one decimal.

| Edit | Scene | Sample | Interactive panel |
| --- | --- | ---: | ---: |
| Frost scale 0 | Stripes | 15.6–24.4 | 15.0–23.4 |
| Refraction scale 0 | Stripes | 1.2–2.0 | 1.2–1.7 |
| Saturation scale 0 | Coffee | 33.6–36.1 | 33.3–35.7 |
| Shadow opacity 0 | Stripes | 9.6–10.9 | 9.3–10.4 |

The three optical edits left the exterior shadow untouched. Removing the shadow changed the sampled backdrop inside the panel too. Defaults restored both panels exactly in the four windows. The live paths used software Vulkan. This comparison does not establish native 2× parity, physical GPU timing, motion between the stops or screen-reader speech.

## Interaction and startup

The [live](linux/live) and [solid](linux/solid) receipts cover X11 and Wayland at both scales and appearances. All 352 settled checkpoints matched. All 224 frame hashes matched the [live](../tree/previews/linux) and [solid](../finish/linux) atlases after one dark X11 repeat. Three early observations of the Style preview differed while it was opening. The receipts preserve those samples separately from the settled states.

The [first dark X11 rest frame](linux/dark-x11-1-initial.png) showed the light trigger. The desktop settings portal had confirmed the dark preference. On the [repeat](linux/dark-x11-1-repeat.png), the example logged two light renders before its first dark render. The untimed tree driver now waits for the requested window appearance. It never uses the color under test to decide readiness. The [follow-up renderer study](../appearance/README.md) checks the first draw independently and preserves the original first-open latency measurements.

## Reproduce

Use the [Mac comparison conditions](../../../../docs/integration.md#add-a-glass-menu) and run `./scripts/compare-menu --textures` at 2× with standard transparency. Repeat with `--calibration FILE` to test an edit. For the 1× reduced host use `--textures --reduced`. The two modes require different preferences and have separate checks.

In the calibration workbench press **U**, then **V**. Focus Layers once and close with Escape. Capture closed, open and dismissed states, using **T** to advance through stripes, shifted stripes, coffee and text. Return to stripes, edit each parameter independently and compare the combined edit against defaults with **B**. Test saturation on coffee. Use the default 930 × 658 pt window. The [workbench grader](../../../../scripts/verify-menu-workbench.py) lists frame names and can collect crops with `--capture DIR` from `DIR/1` and `DIR/2` using filenames such as `light-stripes-open.png`. The saved lossless strips contain the two 240 × 240 pt samples and their 20 pt gap.

For interaction use `GLASS_APPEARANCE=light ./scripts/compare-linux --menu --tree` with and without `--opaque`, then repeat for dark. Regrade the saved studies from the repository root with the following commands.

```sh
root=evidence/interaction/menu/textures
python3 scripts/verify-menu-textures.py "$root/macos/before" --reduced --baseline --check-recorded
python3 scripts/verify-menu-textures.py "$root/macos/after" --reduced --check-recorded
python3 scripts/verify-menu-workbench.py "$root/workbench" --check-recorded
python3 -m unittest scripts.test_menu_textures
```
