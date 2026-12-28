# Disabling a Mac stepper during a hold

Glassloom stopped after the initial click changed Quantity from 10 to 12. In both appearances SwiftUI continued to 20, even though both arrows had dimmed and an external accessibility client had already observed a disabled control at 12. This is a measured difference. The [grader](../../../scripts/verify-stepper.py) requires Glassloom to stop editing as soon as the host disables it.

We ran the [same mouse replay](../../../reference/interaction/StepperReplay.swift) on macOS 27.3.1 (26C91) at 2× on 28 December 2026. It posted AppKit mouse events to a key window showing either the [SwiftUI Stepper](../../../reference/interaction/StepperReference.swift) or the public GlassStepper. A separate process read the Quantity incrementor through [macOS accessibility](../../../reference/interaction/StepperAX.swift). The table shows milliseconds from mouse down. The first repeat comes from a separate uninterrupted hold in the same run.

| Appearance and control | Host disabled | AX confirmed disabled at 12 | First repeat in uninterrupted hold | Mouse up | Edits while disabled |
| --- | ---: | ---: | ---: | ---: | ---: |
| Light SwiftUI | 155 | 314 | 510 | 1,155 | 4 |
| Light Glassloom | 188 | 375 | 507 | 1,241 | 0 |
| Dark SwiftUI | 159 | 314 | 511 | 1,180 | 4 |
| Dark Glassloom | 157 | 314 | 512 | 1,212 | 0 |

Mouse up and re-enabling caused no edits. A fresh click on the lower arrow changed SwiftUI from 20 to 18 and Glassloom from 12 to 10. The focused accessibility element remained the window at all 20 observations. This covers a mouse press without pre-existing stepper focus. It leaves keyboard focus transfer from an already focused control, physical input and spoken output unverified.

The [results](results.json) record all 20 stages per control in each appearance. The first 16 values and callback counts agreed. The last four differed after the extra native edits. Mean absolute RGB error across the disabled 20 × 24 pt face was 1.084 levels out of 255 in light and 1.078 in dark. On re-enabling, SwiftUI had reached the upper limit and dimmed only the upper arrow. Glassloom still had two available arrows. That direct comparison differed by 5.749 and 5.639 levels. Comparing each face with its counterpart at the same arrow availability gave a maximum error of 1.895 across the study.

## Reproduce

Run `scripts/compare-stepper` on a 2× Mac with accessibility permissions and leave the test windows in front. To verify the archived screenshots, callback counts, timing and accessibility snapshots without launching any windows, run the following command from the repository root.

```sh
python3 scripts/verify-stepper.py evidence/verification/stepper-disable --check-recorded
```
