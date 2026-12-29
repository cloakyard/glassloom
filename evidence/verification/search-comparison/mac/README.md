# Search and empty states on Mac

The [hidden Metal replay](../../../../reference/interaction/SearchReplay.rs) exercised the [public example](../../../../crates/glassloom/examples/search/scene.rs) and read its [AppKit accessibility peers](../../../../reference/interaction/SearchPeers.m). On December 29, 2026 an Apple M2 Max running [macOS 27.3.1 and Xcode 27.3](host.txt) produced 96 search frames and 36 empty-state frames in Light and Dark at 2×. Standard contrast and transparency were on. The harness dispatched pointer and keyboard events through GPUI, entered text with the editor input handler and invoked AppKit accessibility presses. No hidden window received a physical tap.

## Scope and completion behavior

The [native toolbar](../../../../reference/interaction/SearchReference.swift) recorded 19 steps from All and eight from Water per appearance, with local mouse and keyboard events in an active window. The replay reproduced all 54 query, scope, count and presentation states in a 600 × 448 pt viewport. The SwiftUI window shrank its content by 36 pt when the scope strip closed. The replay moved the results up by the same amount within its fixed viewport. Glassloom issued one completion callback for Lagoon. SwiftUI issued two.

| Measurement | Result |
| --- | --- |
| Painted scope height and position | 20 pt high, y = 60–80 pt |
| Largest scope fill difference on the same background | 1 sRGB level out of 255 |
| Largest difference across four selected row edges in 16 paired frames | 0 pt |
| White text contrast on the selected row | 4.697∶1 |

The [native All launch](../native/light/swiftui/focus.png) retained the All fill after changing the scope to Water. The binding, filtered results and Glassloom highlight all follow the new value. To compare the Water fill the grader uses the [native Water launch](../native/light/water/focus.png). The [custom suggestions](dark/water-second.png) show the places' colors in place of the reference's decoration. The provider string remains the accessible name and completion value. Each highlighted row measures 284 × 24 pt. The color follows the Web suggestion so white text maintains at least 4.5∶1 contrast.

Each appearance adds 21 interaction states. These cover changing scope via the host, Control–Page Up and Control–Page Down, keeping the highlight through rejected or unchanged updates, activating a nested swatch with a pointer, pressing Lagoon through AppKit, navigating upward, dismissing twice, then changing the results during a press.

A press [started on Lake](before/water-hold.png). Typing two more letters narrowed the results to [Larch](before/water-narrowRows.png) in the same slot. With the slot alone as identity, [letting go](before/water-late.png) committed the wrong result. The [previous state log](before/water.json) records three submissions at release. The row now uses both the completion value and its slot. [Releasing](light/water-late.png) leaves the query at “lar” and two submissions. A [new click](light/water-fresh.png) submits Larch once.

## Empty-state layout and recovery

The [SwiftUI empty-state trees](../../unavailable/swiftui.json) record English, German and Arabic titles, descriptions and actions at 320 × 376 and 820 × 376 pt. All 12 Glassloom layouts exposed the same label order and roles. The largest difference in the four edges of any text or button was 0.5 pt. A 24 em limit keeps the [German description](dark/empty-de-820.png) on two lines even at the wider size. Every AppKit press fired once. The example then replaced the empty state and explicitly focused its search field.

At 200% label text in a 320 × 142 pt panel, each language and appearance also had separate wheel and keyboard passes. The action retained its regular control size. The first pass scrolled to the button and clicked it. The second used GPUI's next-focus operation and pressed Space. Before the focus-entry fix, [the clipped button](before/empty-key-de-320-below.png) could activate while [absent from the visible accessibility tree](before/empty-key-de-320.json). Now focus reveals the [whole button](dark/empty-key-de-320-below.png) before activation. All 12 compact actions ran once and focus reached the new editor.

These comparisons leave physical input, speech, system input method behavior, arbitrary action groups, exact symbol artwork, display timing and other desktop builds unverified. The Arabic check covers mixed-script labels and bounds. It does not verify paragraph shaping or a mirrored application.

## Repeat

With the Rust workspace prepared and Pillow and NumPy installed, run the first command to grade the saved evidence. On a Mac at 2×, the second command captures a new run in a fresh directory using the inspection build. It does not change system appearance. The same grader measures the new frames against the saved SwiftUI references.

```sh
python3 scripts/verify-desktop-search.py
python3 scripts/verify-desktop-search.py --capture target/desktop-search
```
