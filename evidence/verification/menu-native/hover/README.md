# A pointer that stops during a submenu reveal

Move from Style to Weight just as the second panel opens. Before the fix, the pointer could be resting on Weight indefinitely with no third panel. Moving one more pixel opened it. A developer using the standard desktop menu gets the fix without configuring the animation.

## What changed

The shared [menu input handler](../../../../crates/glassloom/src/menu/contact.rs) remembers a real move during the reveal. It rechecks the cursor, input owner, topmost panel, scroll position and command after a frame with visible labels. The normal hover path handles the result. A pointer already parked over a menu when the keyboard opens it cannot create this pending move.

The [AppKit replay](../../../../reference/interaction/MenuReplay.swift) posts local events to the GPUI window on macOS 27.3.1 (26C91) at 2×. Both appearances use motion and transparency. Each capture starts with a fresh click on Layers and one move to Style. These delays are requested intervals between event posts. The operating system can deliver them later.

| Next input | Panels before | Panels after |
| --- | ---: | ---: |
| Move to Weight after 75 ms and stop | 2 | 3 |
| Move to Weight after 150 ms and stop | 2 | 3 |
| Move to Weight after 470 ms and stop | 3 | 3 |
| Move at 75 ms and immediately leave | 2 | 2 |
| Move at 75 ms and immediately press Left | 1 | 1 |
| Press Ink at 75 ms and release after 460 ms | 2 | 2 |

Every event receipt records zero commands and no selection change. In both appearances, the two early images now match the settled image pixel for pixel. The [replay check](verify.py) also measures all three panel interiors against each window’s rest frame. It rejects an unfocused capture. The first light baseline lost window focus during a VM handoff and was repeated. This comparison exercises Glassloom before and after the change. The [separate SwiftUI comparison](../retina/README.md) measures geometry and color.

## Reproduce

Run `python3 evidence/verification/menu-native/hover/verify.py` to recheck all 32 frames. For a live run on a 2× Mac, allow screen recording, keep the probe in front, and leave Reduce Motion, Increase Contrast and Reduce Transparency off.

```sh
cargo build --locked -p glassloom-probe
out=$(mktemp -d)
for theme in light dark
do
  GLASS_MENU_SUBMENUS=1 GLASS_MENU_EARLY_HOVER=1 \
    "${CARGO_TARGET_DIR:-target}/debug/glassloom-probe" --capture-menu "$out/$theme" "$theme"
done
python3 evidence/verification/menu-native/hover/verify.py --capture "$out"
```

The [baseline](before/light/events.json) used `54777997d` with the same Swift replay added. The [updated capture](after/light/events.json) used the runtime in `e1276a2ab`. The saved test uses one placement and the default timing. It does not establish all-frame fidelity, motion performance or behavior on other display scales.
