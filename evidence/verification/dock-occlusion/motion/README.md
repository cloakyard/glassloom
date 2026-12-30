# Restoring the tab lens during a drag

With a finger held just outside a row of unequal tabs, turning Reduce Motion on and off could leave the lens as wide as the selected middle tab. The next movement shrank it by as much as 88 CSS px. The [shared dock controller](../../../../ports/web/editor-dock.mjs) now retains the latest horizontal displacement during reduced motion. When motion resumes, it restores the end tab's width and resistance without carrying velocity from a hidden animation. Reduced motion skips the spring calculation on each move.

## Results

In Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), the [touch replay](../../../../site/scripts/test-tab-grip.mjs) held a finger over the 148 px middle tab, then dragged past a 60 px or 92 px tab at the end of the row. It tested 390 and 820 px viewports, both writing directions and both ends. The browser received the same injected touch through its input protocol while Playwright changed its emulated Reduce Motion preference.

| End of gesture | [Previous](before.log) | [Updated](after.log) |
| --- | ---: | ---: |
| Cancel outside the row | 0 / 8 | 8 / 8 |
| Cross to the opposite end during reduced motion and lift outside | 0 / 8 | 8 / 8 |
| Return to the end tab and lift inside | 0 / 8 | 8 / 8 |

Each result compares the restored lens with a settled full-motion hold at the same edge before release. The logged arrays contain left edge, width and signed tension. The allowed differences are below 0.05 CSS px on each geometric value and 0.002 on tension. These limits check continuity against the control's own held pose. While motion was reduced, all 24 gestures showed the middle tab with zero tension. Cancellation and outside release preserved the selection. Re-entry selected the end tab exactly once and moved focus there.

The separate synthetic pointer checks passed 576 releases per engine in Chromium, Firefox 162.0.1 and WebKit 27.2. In each engine, 2,880 small movements during a settled hold caused no geometry reads or invalidations. The live preference change was tested only in Chromium. Physical touch, native system notification timing, displayed frame cadence and a SwiftUI comparison of this interruption remain unverified.

## Repeat

Run from the repository root with the site dependencies and Playwright browsers installed. The baseline flag records mismatched poses while keeping selection and input checks active.

```sh
before=$(mktemp -d)
git archive 1fc942003 ports/web | tar -x -C "$before"
node site/scripts/test-tab-grip.mjs "$before/ports/web" --baseline
node site/scripts/test-tab-grip.mjs
```
