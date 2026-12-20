# Linux glass during focus, contrast and motion changes

On 20 December 2026, 24 windows ran on Mesa 25.0.7 llvmpipe Vulkan with LLVM 19.1.7. The study covers X11 under Xvfb and Openbox, and Wayland under headless Sway. Both ran light and dark at 1× and 2×. Each window had an isolated D-Bus session with the GTK settings portal. No host preference changed.

Run `./scripts/compare-linux --preferences OUTPUT` with Docker. To regenerate these strips, run `python3 scripts/verify-desktop-preferences.py OUTPUT --output evidence/interaction/desktop-preferences`. To regrade the saved run, use `python3 scripts/verify-desktop-preferences.py evidence/interaction/desktop-preferences --check-recorded`.

A separate [startup check](../../../ports/linux/preferences-startup.py) holds the motion reply open in a private X11 session. The first render must already use the available dark theme and high contrast. This tests the settings passed to the renderer. Startup latency and the time to the first visible buffer are separate measurements.

The [results](results.json) keep independent RGB digests, the lab’s render sequence, control callbacks and AT-SPI states. Every pair produced identical crops across compositors. Each PNG stacks the crops in time order. The 24 windows contributed 472 samples, with 35 per material window and 12 per control window. The probe waits for the first nonblack buffer at startup, then takes one sample per state after a fixed settling interval. Sway uses the transparent capture cursor so a held pointer cannot cover the thumb. The slider crop excludes its per-frame counter.

## Material

[Light 1×](light-1-material.png) · [Light 2×](light-2-material.png) · [Dark 1×](dark-1-material.png) · [Dark 2×](dark-2-material.png)

All eight recorded material windows started with the requested theme and high contrast. Each strip follows the same [frame order](frames.json).

Under CPU contention, two additional cold X11 launches exceeded the wait for a visible buffer. A separate X11 run at 1× rendered twice at standard contrast before switching to high contrast. All 35 settled crops matched the repeat with less load. The 100 ms settings deadline still allows a fallback first draw when the portal is late.

| Rows | What to look for |
| --- | --- |
| 1–7 | Clear, Regular, Frosted, edited Regular at high and standard contrast, default Regular at standard contrast, then high contrast again. The edit sets saturation to zero and rim width to 0.75×. Only standard contrast shows this edit. |
| 8–19 | Clear, Frosted and Regular each lose focus to a second GTK window. The lab stays inactive while contrast changes from high to standard and back. The fourth row for each preset shows the return of focus. Inactive Clear keeps its diffuse appearance through the contrast change. |
| 20–27 | Bare steps, high contrast, edited high contrast, inactive high contrast, inactive standard contrast, active standard contrast with and without edits, then restored high contrast. |
| 28–30 | Regular, Frosted and Clear with the default continuous corners. The first three rows use explicit circular ends. |
| 31–35 | Clear with the inactive refraction scale set to zero, first active and then inactive. The next two rows show inactive Clear with surface refraction disabled, then restored. The last row returns to active Clear. |

Each group uses the same Regular surface and finish. The verifier samples eight members, five joins and six points beyond the contours. It compares the pair, uneven horizontal trio and vertical trio separately. This catches lost bridges, paint outside the outlines and missed changes in one group. We still need native high-contrast group captures to quantify the optical match.

### Comparison with SwiftUI

The verifier registers each [SwiftUI](../../macos/contrast/increased/) frame against the bare tonal steps, averaging the 2× references for the 1× comparison. The interior excludes the label and outer 2 pt. These are the largest active mean absolute RGB errors against SwiftUI across both scales, in levels out of 255. The [baseline](baseline/) contains the original seven-row strips from [c784d1e2](https://github.com/cloakyard/glassloom/commit/c784d1e294e34ada3911aeda9611d1aaadbacd64).

| High-contrast region | Before | After |
| --- | ---: | ---: |
| Clear rim, either theme | 15.984 | 5.056 |
| Dark Regular interior | 7.797 | 1.279 |
| Dark Regular rim | 9.356 | 4.890 |
| Light Regular rim | 11.940 | 4.345 |

The table compares circular ends throughout. Clear’s worst interior error was 0.952/255. High-contrast Frosted matched its baseline exactly. Both standard Regular samples matched outside the outer 2 pt and the antialiased boundary. Continuous corners measured 6.194/255 on the light Regular rim.

### Inactive Clear

The [full-size SwiftUI steps](../../macos/activation/) come from a standard-contrast window. Inactive Clear had identical pixels at both Linux contrast settings. We compared the two inactive refraction settings from the same window against this independent reference. At zero scale the image also had to match an explicit `.refraction(false)` on the surface. Refocusing had to restore active Clear exactly.

| Appearance and scale | Rim, refraction off | Rim, refraction on | Interior, off | Interior, on |
| --- | ---: | ---: | ---: | ---: |
| Light 1× | 14.348 | 6.952 | 5.450 | 4.293 |
| Light 2× | 13.703 | 5.604 | 4.565 | 3.505 |
| Dark 1× | 14.266 | 6.393 | 5.860 | 4.630 |
| Dark 2× | 13.629 | 5.092 | 4.925 | 3.800 |

For the separate [high-contrast contact sheets](../../macos/contrast/metal/focus/) we resize a 260 × 92 pt region to 232 × 82 pixels with Lanczos. The interior excludes the label and outer 3 pt. The largest inactive rim error here was 7.973/255 on light Regular. The [offscreen check](../../../scripts/check_wgsl.py) also compares all three inactive presets to a full-resolution color chart.

## Controls

Each strip follows one drag. The first five rows show the held thumb, high contrast, the finish edit, standard contrast with that edit, then high contrast again. The next four show reduced motion, a reversal, the return and resumed motion. The last three show standard contrast with the edit, the original profile and release outside the control.

[Light switch](light-2-switch.png) · [Dark switch](dark-2-switch.png) · [Light slider](light-2-slider.png) · [Dark slider](dark-2-slider.png)

The switch kept its bound value off until release and emitted one change to on. Reduced motion replaced the lifted lens with a solid thumb. The slider kept its held shape and focus, with exactly three callbacks at 75, 30 and 75. Both restored the previous finish when high contrast ended. These are settled states on a software adapter. They do not measure hardware latency or establish a native macOS motion match.
