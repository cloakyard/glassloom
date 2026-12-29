# Swipe row focus after direct input

The row kept focus without a keyboard outline at all 76 direct input checkpoints. The keyboard outline appeared at all 176 keyboard checkpoints. Previously, direct input left a ring 68 times. In the other eight cases WebKit moved focus to the page, so the next keyboard command missed the row.

| Expected focus and outline | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Row focused without a ring during a press and after release | 0/32 | 32/32 |
| Row focused without a ring after choosing an action by pointer or tapping again | 0/44 | 44/44 |
| Keyboard outline and correct tray state on switching back to keys | 36/44 | 44/44 |
| Tab into the row, reveal actions, Tab to an action, return by Escape or Enter, activate from the row | 132/132 | 132/132 |
| **Total** | **168/252** | **252/252** |

The [test](../../../../site/scripts/test-swipe-focus.mjs) used the packaged swipe component and presentation stylesheet. It records the focused element, computed outline, browser `:focus-visible` match, focus marker and open state. All 22 sequences also verified the exact command callbacks and checked that destroying the row removed the tray, transform, expansion state and focus marker. Another arrow press after destruction could not restore them.

On December 29, 2026, Playwright drove Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1. Each ran a touch tap, mouse click and mouse drag in light left-to-right and dark right-to-left layouts at 390 × 520 CSS px and 2× scale. Chromium added browser-routed touch swipes and pen drags. Each initial press and repeat tap produced a trusted pointer event. WebKit used Option+Tab to reach buttons. The results cover browser focus and computed outlines. Physical touch, stylus hardware, screen readers and displayed pixels remain unverified here.

Run from the checkout root with the versioned module directory from a Web package. The earlier package was `glassloom-fc02c3341c1ba04b`. The revised one was `glassloom-4c19128f4a2a2198`.

```sh
node site/scripts/test-swipe-focus.mjs "$BEFORE_MODULE" --baseline
node site/scripts/test-swipe-focus.mjs "$AFTER_MODULE"
```
