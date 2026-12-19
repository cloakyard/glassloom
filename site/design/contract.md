# Liquid Glass design review

Use Apple’s [Adopting Liquid Glass](https://developer.apple.com/documentation/technologyoverviews/adopting-liquid-glass) and [Meet Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/) as the design reference. Compare Glassloom with SwiftUI at the same size, display scale, appearance and input state.

## What to check

- **Hierarchy** — Use glass for navigation and controls above content. Group related actions on one surface. Keep text, icons and writing fields sharp. A document or private field never supplies backdrop pixels.
- **Material** — Inspect Clear, Regular and Frosted over light, dark and detailed backgrounds. Compare the outer 2 pt separately from the interior. Check refraction during motion, tint, shadow, clipping and overlap in both paint orders.
- **Selection** — Keep one indicator aligned with the active destination through press, drag, cancellation and rotation. Give keyboard focus its own visible ring. Use [tabs](https://developer.apple.com/design/human-interface-guidelines/tab-bars) for destinations, pickers for values and buttons for actions.
- **Access** — Keep touch targets at least 44 CSS pixels across in the Web editor. Check labels, focus return, disabled actions and keyboard operation. Aim for at least 4.5∶1 text contrast and 3∶1 for focus and field boundaries. Check reduced motion, increased contrast and solid controls with the renderer unavailable.

## How to verify

Use the [calibration guide](../../docs/integration.md#calibrate-a-shared-glass-profile) to compare the optics. Run the [Web editor checks](../../ports/web/README.md#measure-the-editor) for interaction, layout and uploads. After an interrupted edit or graphics restart, verify the draft, selection and first restored frame. Report hardware and software rendering separately. Follow the [parity criteria](../../docs/roadmap.md#the-parity-test) before claiming a match.
