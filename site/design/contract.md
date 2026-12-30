# Liquid Glass design review

Only SwiftUI Liquid Glass, iOS 27 and iPadOS 27 guide Glassloom’s design. Follow Apple’s [Liquid Glass guidance](https://developer.apple.com/documentation/technologyoverviews/adopting-liquid-glass) for material and hierarchy. Use iOS 27 for phone behavior and iPadOS 27 for tablet, split window and pointer behavior. Keep all components and templates local to Glassloom.

For Web controls, start with the phone and tablet interactions. Check a tablet with touch and a trackpad in the same session. Review the first press, hold, drag in both directions, edge resistance, release, interruption and re-grip before the spring settles. Verify the committed value, keyboard focus and reduced-motion path separately. Record missing device or input coverage.

Compare with SwiftUI at the same size, display scale, appearance and input state. Record the OS version for each capture. Browser emulation can exercise layout and input handling. A claim of device fidelity requires a matching native recording.

## What to check

- **Hierarchy** — Use glass for navigation and controls above content. Group related actions on one surface. Keep text, icons and writing fields sharp. A document or private field never supplies backdrop pixels.
- **Typography** — Follow [Apple’s text styles](https://developer.apple.com/design/human-interface-guidelines/typography). Give reading text a scalable role, preserve script shaping and scale line height with size. Test at 200%, including the held state, long translations and right-to-left layout. Check [Dynamic Type separately](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/README.md) and record any compact exceptions.
- **Material** — Inspect Clear, Regular and Frosted over light, dark and detailed backgrounds. Compare the outer 2 pt separately from the interior. Check refraction during motion, tint, shadow, clipping and overlap in both paint orders.
- **Selection** — Use [tabs](https://developer.apple.com/design/human-interface-guidelines/tab-bars) for stable destinations, pickers for values and buttons for actions. Keep one neutral inset capsule concentric with the bar. Tint the selected symbol and label. During a drag, follow the contact while keeping the current panel until release. Check realignment after cancellation, mirroring and rotation. Give keyboard focus its own ring.
- **Access** — Keep touch targets at least 44 CSS pixels across in the Web editor. Check labels, focus return, disabled actions and keyboard operation. Aim for at least 4.5∶1 text contrast and 3∶1 for focus and field boundaries. Check reduced motion, increased contrast and solid controls with the renderer unavailable.

## How to verify

Use the [calibration guide](../../docs/integration.md#calibrate-a-shared-glass-profile) to compare the optics. Run the [Web editor checks](../../ports/web/README.md#measure-the-editor) for interaction, layout and uploads. After an interrupted edit or graphics restart, verify the draft, selection and first restored frame. Report hardware and software rendering separately. Follow the [parity criteria](../../docs/roadmap.md#the-parity-test) before claiming a match.
