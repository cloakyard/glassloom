# Focus rings over moving glass

The [Ubuntu WebGPU check](https://github.com/cloakyard/glassloom/actions/runs/52453876196/job/162266644562) detected 66 changed pixels in a 202 × 32 px crop when hiding the player beneath the tab bar. Each channel moved by at most one level. All the differences fell around the left tab, similar to the [earlier observation](../../../interaction/convergence/orbit-webkit/README.md#hosted-phone-recovery-and-dock-overlap). Consecutive frames were already stable.

The Mac replay of the earlier player passed with touch alone. Focusing Listen with the keyboard during the same held drag reproduced the failure in the [shown](before/WebGPU-player-shown.png) and [hidden](before/WebGPU-player-hidden.png) frames. Two pixels changed by one level. This isolates a condition that reproduces the symptom. The hosted screenshots alone cannot establish the compositor's internal cause.

In the same local comparison, CSS isolation and paint containment each left two pixels changed. A transform layer hint on the focused button brought the difference to zero. The [shared dock rule](../../../../ports/web/editor.css) applies the hint only for visible keyboard focus on a live dock with rendered tab content. This avoids requesting layers for every tab. Layer allocation and memory cost depend on the browser.

## Results

The [full test](../../../../site/orbit/test.mjs) now runs the held overlap check twice. It explicitly requires a visible focus outline at least 2 px wide during the keyboard case. Each pass compares stable captures byte for byte, removes the clip to prove the player reaches the crop and restores it to check the original pixels. The glass submission count must stay unchanged.

| Chromium 161, SwiftShader | Touch | Keyboard | Seek rail |
| --- | ---: | ---: | ---: |
| WebGL 2 | 0 changed | [0 changed](after/WebGL2-player-keyboard-shown.png) | 0 changed |
| WebGPU | 0 changed | [0 changed](after/WebGPU-player-keyboard-shown.png) | 0 changed |

Recorded on December 29, 2026 on macOS 27.3.1 (26C91), Apple M2 Max. Playwright used emulated touch in a 390 × 844 viewport, dark appearance, normal motion and keyboard focus. The previous module was `glassloom-6b2c82d0aa282862`. The new module is `glassloom-fc7b7401e524eb8c`. The new offline HTML SHA-256 is `01fb97249950f3ba4a70d1e9894f695bb33c38e5ef2288b5ec885a509d68c76b`. WebKit 27.2 and Firefox 162 also passed the opaque player tests. They did not run GPU image comparisons. Hosted Linux, hardware composition and phone input still require separate checks.

## Repeat

Run the archived check with Pillow. For new captures, install the [Orbit prerequisites](../../../../site/orbit/README.md#run-the-player) and Playwright browsers. Use a new output directory.

```sh
python3 evidence/verification/orbit/overlap/verify.py
node site/orbit/build.mjs target/Orbit-focus.html
ORBIT_PAINT_SAMPLES=target/orbit-focus node site/orbit/test.mjs target/Orbit-focus.html
```
