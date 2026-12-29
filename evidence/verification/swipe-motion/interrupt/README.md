# Catching a swipe after a full action

After a full swipe triggered Later, a tap followed by a 12 CSS px nudge on the returning row could trigger it again. The first catch also put Flag back into the tray. The [Web control](../../../../ports/web/swipe.mjs) now keeps the original command visible and inert through each catch. A second invocation requires a new full pull.

## Browser-routed touch

The [Chromium test](routed.mjs) sent touch contacts through the browser to a 360 × 82 CSS px row. It opened the leading and trailing edges in each reading direction. The first 239 px pull committed Later. A tap paused and restarted the return. The third press then nudged the face 12 px.

All four [earlier trials](trusted-before.jsonl) invoked Later twice. All four [revised trials](trusted-after.jsonl) invoked it once. Every recorded pointer event was trusted and reached the row button. All eight rows ended closed and focused. The driver seeks the browser’s release animations to 16 ms after each lift, so the next contact lands while the face is still beyond the 189 px threshold. The driver controls this timing to reproduce the failure.

## Scripted interruptions

The [three-engine test](../../../../site/scripts/test-swipe-interrupt.mjs) also checked the open state, button focus, keyboard outline, visible geometry, tray availability and pending animations. The table counts whole passing sequences.

| Sequence | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Cancel during a pull | 288/288 | 288/288 |
| Add a second finger, lift the first finger first | 288/288 | 288/288 |
| Add a second finger, lift the second finger first | 288/288 | 288/288 |
| Lift, grip again, move 12 px and cancel | 264/288 | 288/288 |
| Tap a committed return, catch again and nudge | 0/24 | 24/24 |
| Move vertically during a committed return, catch again and nudge | 0/24 | 24/24 |
| Tap, catch again and pull 213 px | 0/24 | 24/24 |
| Tap, catch again and pull 214 px | 0/24 | 24/24 |
| **Total** | **1,128/1,248** | **1,248/1,248** |

- All 120 catches of committed returns previously changed the tray contents from Later to Later and Flag. Of these, 72 also repeated Later without a new full pull. Both counts fell to zero. All 24 new 214 px pulls still invoked Later a second time. The 25 px pickup and 189 px threshold apply to the new contact’s own travel.
- Each case injected a late click and then requested the outside action by keyboard. No late click added a call. Each keyboard check invoked the intended action once. The JSON fields `atInterrupt` and `afterLate` give the callback counts before and after the late input. The `calls` list includes the final keyboard command.
- The first four groups combine 60, 130 and 239 px strokes from open and closed positions, on both edges and in both reading directions. Only the 239 px trials enabled full swipe. Each group used normal and reduced motion. In all 144 normal-motion catches at 48 ms the face followed the next 12 px move within 0.1 px. With reduced motion the first release had already landed, so the new press used the ordinary pickup distance.
- The last four groups held the initial pull until 400 ms after touch down. In normal motion the first catch came 16 ms into the return. The next catch came 16 ms into the restarted return for a nudge or 240 ms into it for a new long pull. All trials used two 70.375 px action slots.

## Reproduce

The December 29, 2026 comparison used macOS 27.3.1, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. The two Web builds were `glassloom-4e75ed0cb4922a1b` and `glassloom-d6739b7e5b8858a8`. The scripted cases use synthetic pointer events, 60 and 120 Hz frame schedules and the component’s release animations. Repeating the revised scripted run produced identical records. The separate browser-routed cases use Chromium touch emulation. Physical input, frame delivery, screen reader behavior and native motion fidelity remain separate checks.

Install the [browser dependencies](../../../../docs/agent-inspection.md#first-replay). From the checkout root, set `MODULE` to the versioned directory in the extracted Web package. Add `--baseline` to record the older failures.

```sh
node site/scripts/test-swipe-interrupt.mjs "$MODULE"
node evidence/verification/swipe-motion/interrupt/routed.mjs "$MODULE"
```
