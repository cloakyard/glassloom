# Changing the parent of a held command

Hold **Set → Notes**, then replace Set with Kit. Notes is still the second command and occupies the same rectangle. Previously the release ran **Kit → Notes**. Restoring Set before release could also reactivate the old press. The [shared input code](../../../../crates/glassloom/src/menu/contact.rs) now requires a new press after either change.

| Mouse | Before | After |
| --- | --- | --- |
| Set changes to Kit | ![Notes stays highlighted under Kit](replace-before.png) | ![The highlight clears under Kit](replace-after.png) |
| Release | ![The replacement command runs and the menu closes](late-up-before.png) | ![Both panels stay open](late-up-after.png) |

The first nested press records each ancestor’s index, label and shortcut. Revalidation reuses that path and follows only those indices. Editing a sibling leaves the press intact. A deferred hover checks the same path. Changing only a callback behind otherwise identical commands is still indistinguishable.

## Mac replay

On December 30, 2026 the [hidden Metal replay](../../../../reference/inspection/menu.rs) passed 34 of 38 scenarios before the change and **38 of 38 after**. Each build ran 2,816 checks across 371 checkpoints. Both used the renderer from `29aed9b5d` and the same expanded fixture. Only the menu contact implementation changed. The [receipts](replays.json) include the settings, build hashes and four paired traces. Each trace ends with one fresh selection of Set → Notes on the corrected build.

The Apple M2 Max ran macOS 27.3.1 with a hidden 360 × 200 pt window at 2× in Light appearance. GPUI handled simulated mouse, keyboard and direct touch events. Activation was simulated. Reduce Motion, Reduce Transparency and Increase Contrast were off. The experiment covers command ownership. Physical input, assistive technology, SwiftUI timing and other platforms remain unverified for these cases.

## Repeat

```sh
python3 scripts/inspect-macos.py suite native/menu --capture frames --jobs 3 --json
python3 -m unittest scripts.test_inspect_macos.Inspection.test_nested_menu_ownership
```

The first command needs macOS. The second checks the saved runs. At `late-up`, both panels should remain visible with zero callbacks. At `row-release`, the new press should produce exactly one callback.

## Full Mac replay

With the menu changes and the new [diffusion settings](../diffusion/README.md), the full hidden-window suite passed all 451 scenarios on December 30. The M2 Max ran macOS 27.3.1 in Light appearance at 2× with four workers. These are simulated controls and inputs. The suite checks state and rendering offscreen and cannot measure presentation on the display.

| Scene | Passed scenarios | Checkpoints | Passed checks |
| --- | ---: | ---: | ---: |
| `native/check` | 31 | 176 | 1,848 |
| `native/command` | 35 | 287 | 3,004 |
| `native/context` | 22 | 168 | 1,710 |
| `native/library` | 3 | 31 | 338 |
| `native/menu` | 38 | 371 | 2,816 |
| `native/range` | 72 | 533 | 5,050 |
| `native/scroll` | 4 | 43 | 446 |
| `native/soundings` | 55 | 402 | 3,110 |
| `native/split` | 21 | 137 | 1,191 |
| `native/stepper` | 31 | 238 | 2,230 |
| `native/strength` | 31 | 266 | 3,391 |
| `native/studio` | 12 | 125 | 1,583 |
| `native/tabs` | 18 | 136 | 1,099 |
| `native/timeline` | 30 | 233 | 2,076 |
| `native/toggle` | 16 | 59 | 470 |
| `native/views` | 32 | 279 | 2,694 |
| Total | 451 | 3,484 | 33,056 |

Run `python3 scripts/inspect-macos.py suite --jobs 4 --capture failure --json` on macOS. Check that the top-level `phase` is `suite` and `status` is `passed`. For each scene in `results`, count passing entries, sum the lengths of `observations.checkpoints` and sum `checked`. This run used input `c4dcb7981a0a2c4308d2f8f2b1c4fa00abb775afad3bc147bc276f8ce8a314e7`.
