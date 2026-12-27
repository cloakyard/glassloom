# Glass Studio on Metal

On December 27, 2026 the visible Glass Studio window and the hidden GPUI renderer agreed to **one RGB level** throughout the lens in all ten comparisons. The [measurements and frame hashes](display.json) cover the clear circle and rounded tile over River delta on macOS 27.3.1, Apple M2 Max, 2×, light appearance, standard motion and transparency. Input was synthetic mouse input. This checks whether the inspection tool sees the rendered app. SwiftUI fidelity, physical input latency and the intervening motion still need separate tests.

| Checkpoint | Center in points | Width and height | What changes |
| --- | --- | --- | --- |
| Hold | 248, 213 | 216 pt | The face expands 8 pt on each side. |
| First rest | 371, 235 | 200 pt | The first drag crosses the ridge and reverses. |
| Settled | 248, 213 | 200 pt | The second drag returns to the starting position. |
| Flat | 248, 213 | 200 pt | The Refraction switch turns off. |
| Final | 248, 213 | 200 pt | Switching it on restores the whole face. |

The [inspector](../../../../reference/inspection/studio.rs) samples four sides and four corners against the unobstructed photograph. At rest, the circle leaves the corner samples untouched. The tile covers them. When refraction switches off, two 12 × 12 pt patches near the top and right edges must each change across at least half their pixels. A broad center sample missed the effect on the tile because most of its interior stays flat.

The [comparison](../../../../scripts/compare-studio-metal.py) verifies each hidden PNG hash, converts tagged captures to sRGB and removes the 64 px title bar. It compares a fixed 432 × 432 px square at each expected center without realigning, resampling or searching for a better fit. Mean absolute error ranged from 0.112 to 0.134 levels on a 0–255 scale. Exactly 2,401 pixels per frame differed by over four levels, all on the top divider or the lower window corners. The check excludes the top pixel row and two 32 × 32 px bottom corners from the four-level content limit. The lens limit is one level. Substituting the settled circle for its flat capture failed only that checkpoint.

## Repeat on a Mac

Use Python 3 with Pillow and NumPy. From the repository root, run the [hidden suite](../../../../docs/agent-inspection.md#inspect-glass-studio) in a logged-in session.

```sh
mkdir -p target
python3 scripts/inspect-macos.py suite native/studio --capture frames > target/studio-metal.json
```

For the [visible replay](../../../../scripts/capture-studio-metal.swift), use the packaged Glass Studio app with bundle ID `com.cloakyard.glassloom.studio` on the same 2× display. Set River delta, Circle, Clear, size 6, zoom 100%, Refraction on, grid off and caption empty. Start with the lens over the photo. Leave the app uncovered. The title bar on this Mac was 32 pt. A centered window originally measured 673 pt tall, giving the client an extra point and shifting the photo. Resize to 980 × 672 pt for the 980 × 640 pt client.

The next commands resize the window and drive the system pointer for about 20 seconds. They need macOS Accessibility and Screen Recording access. Use a fresh output folder. The script checks the foreground window before each gesture, captures only Glass Studio and leaves the circle selected.

```sh
osascript -e 'tell application "System Events" to tell process "Glass Studio" to set size of window 1 to {980,672}'
swift scripts/capture-studio-metal.swift target/studio-visible
python3 scripts/compare-studio-metal.py target/studio-metal.json target/studio-visible
```

Keep the local screenshots with the JSON for review. Only the measurements and hashes are archived here. See the [Linux checks](../../../linux/glass-studio/README.md) for the 1× software Vulkan run.

## Interrupted drags in the hidden window

The [December 27 replay](grip.json) passed all 11 Studio cases, with
1,475 checks across 116 frames. The four new cases added 541 checks
and 46 frames. Before the fix, resize failed five checks, Escape failed
18, focus transfer failed 19 and a second press on the expanded rim
failed four. All four now pass. The receipt records each checkpoint’s
viewport, lens center, focus, grip and PNG digest. The full catalog run
passed 7,354 checks across 763 frames in 100 scenarios.

Run the suite above for Studio alone or run the complete catalog with
`python3 scripts/inspect-macos.py suite --capture frames --jobs 4`.
For the resize case the harness drives the normal GPUI bounds handler
directly while a simulated mouse button is down. Deactivation is also
simulated. See the [Linux compositor replay](../../../linux/glass-studio-grip/README.md)
for a real window resize with virtual desktop input. The earlier visible
Mac comparison covers the two River shapes only.
