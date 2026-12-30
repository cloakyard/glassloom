# Nested menus on Ubuntu ARM

On December 30, 2026 we replayed the Glassloom 0.3 menu example in UTM with Ubuntu 26.10 arm64, X11 on Xvfb, Openbox and Mesa 26.2.4 llvmpipe. The driver used xdotool pointer and keyboard input plus AT-SPI actions and state reads. The [SwiftUI comparison](../retina/README.md) used Quartz keyboard input on macOS 27.3.1 (26C91) at 2×. The comparison uses each row’s own trailing edge to account for different text widths. The archive labels transparent runs `clear` and opaque runs `solid`. Both used the example’s default material strength.

## The parent keeps its backdrop

In the light appearance, expanding Style changed the blank part of the row by −12, −20, −22 in captured RGB. In dark mode the change was +22, +13, +11. SwiftUI changed by −15, −20, −22 and +19, +14, +13 respectively. We sampled each unselected ancestor before and after opening the next level. The independent [menu grader](../../../../scripts/verify-menu-tree.py) checks the tinted area against the original pixels and checks the active row separately. The opaque fallback still uses solid parents and produces no glass pipeline events.

| Chevron center from row end | Right-opening 1× | Left-opening 2× |
| --- | ---: | ---: |
| [Previous Linux recording](../../../interaction/menu/tree/previews/linux/) | 12 pt | 12.25 pt |
| Ubuntu, Style and Weight | 18 pt | 18.25 pt |
| SwiftUI Style reference at 2× |  | 18.25 pt |

The SwiftUI reference opens to the right. The 2× Ubuntu run opens to the left because the trigger is near the screen edge. Both use left-to-right text.

## Pointer entry during reveal

The first run used the unmodified [Linux driver](../../../../ports/linux/menu_tree.py). All six runs activated Heavy by keyboard, Fine by dragging and Heavy again using AT-SPI. During the following disabled-row check, [five of six runs](before-150.log) stalled before Medium appeared. The pointer could enter Weight before the submenu showed its labels. Waiting 470 ms on Style instead of 150 ms made that problem disappear. The [settled series](470/) keeps this diagnostic comparison with the original binary. Only that one wait changed.

The [shared hover fix](https://github.com/cloakyard/glassloom/commit/e1276a2ab0a2c5e69829d545cc62d64ce3c30337) records a real movement into a revealing branch and checks that the same command is under the stationary pointer once the labels appear. Moving to another row must cancel that intent.

| Earlier build | With the hover fix |
| --- | --- |
| ![Weight stays closed after early entry](before/fast.png) | ![Weight opens while the pointer rests](after/fast.png) |

The [isolated X11 probe](hover.py) first measures both targets from AT-SPI. It sends a single move from Style to Weight with 75, 150 or 470 ms of requested dwell on Style. A fourth run moves on to Soundings before the labels appear. After at least 850 ms without another move the verifier compares the pointer coordinates, menu tree, selected rows and actual pixels at the Medium row. These times measure input intervals inside the guest. Frame latency needs independent measurement.

| Style dwell | [Earlier build](before/tree.json) | [With the fix](after/tree.json) |
| --- | --- | --- |
| 75 ms | Weight stayed closed at 79.18 ms | Opened after 77.04 ms on Style |
| 150 ms | Weight stayed closed at 152.32 ms | Opened after 153.20 ms on Style |
| 470 ms | Opened after 472.16 ms on Style | Opened after 480.19 ms on Style |
| Leave for Soundings | Only Soundings focused | Only Soundings focused |

Both versions kept the command count at zero during the isolated pointer test. Outside dismissal returned focus to Layers. With the fix, all [six original runs](150/) passed all 22 stops, including the disabled command, with the original input timing. The first AT-SPI reads for the two keyboard previews preceded expansion. The final checks waited for the expected children.

In the four transparent runs the new binary built a single ordinary pipeline per process in 104.36–108.20 ms. The earlier settled series measured 103.72–108.47 ms on the same software renderer. The ranges overlap. This measures pipeline preparation in a development build, so it does not establish hardware animation performance.

## Recheck

Use Python 3.10 or newer with NumPy and Pillow at the repository root. The verifier decompresses the RGB atlases, checks all 14 frame hashes for each case and reruns the 22-stop grader, including keyboard previews, drag, crossing, AT-SPI activation, disabled commands, sibling hover and outside dismissal.

```sh
python3 evidence/verification/menu-native/ubuntu/verify.py
```

For new captures, use the [Linux port](../../../../ports/linux/) on Ubuntu ARM with Mesa lavapipe, vulkan-tools, Xvfb, xdotool, Openbox, Python GI and Pillow, AT-SPI and the GTK desktop portal. The runner uses temporary settings and a private X11 display. Use new output directories for every attempt.

```sh
scripts/prepare-linux
export CARGO_TARGET_DIR="$PWD/target/menu-ubuntu"
cargo build --manifest-path ports/linux/Cargo.toml --locked --example menu
MENU="$CARGO_TARGET_DIR/debug/examples/menu"
check=evidence/verification/menu-native/ubuntu
"$check/run.sh" "$MENU" /tmp/menu-tree
"$check/run.sh" "$MENU" /tmp/menu-hover --hover
python3 "$check/verify.py" --capture /tmp/menu-tree
python3 "$check/verify.py" --hover /tmp/menu-hover/hover
```

The optional `--settled` switch on both the runner and tree verifier reproduces the longer wait. This check covers one teal background, two appearances and two scales with transparent panels plus 1× opaque panels. Wayland, right-to-left text, physical GPU timing, touchscreen input and spoken screen-reader output remain unmeasured here.
