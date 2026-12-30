# Postcard review motion on macOS

On December 30, 2026 the same ARM64 debug build ran twice on macOS 27.3.1 (26C91) with Xcode 27.3 (27C47) and standard motion. The [driver](../../../../reference/interaction/PostcardMotion.swift) sent Quartz keys directly to Postcard. Space opened the photo review, Escape dismissed it and the enabled Share button regained AX focus. An early Escape interrupted the next entry. A second Escape during the reversal left the cancellation count at two. The third review opened fully and closed, for three cancellations per run. No clipboard or external destination was used.

| Observation | [First run](report.json) | [Repeat](repeat/report.json) |
| --- | --- | --- |
| Complete window samples | 360 | 394 |
| Distinct intermediate artwork positions on first rise / fall | 19 / 18 | 19 / 18 |
| Early Escape after Space | 178.8 ms | 171.8 ms |
| Additional Escape after the first | 68.8 ms | 66.7 ms |
| Interrupted rise / fall positions | 7 / 14 | 6 / 14 |
| Highest artwork edge during interruption | 404.5 pt | 415.5 pt |
| Final rise / fall positions | 17 / 18 | 19 / 18 |

The [first strip](columns.png) and [repeat strip](repeat/columns.png) retain one column per complete ScreenCaptureKit frame. Each column averages the 12 pt wide region from x=50 to 62 pt over the 480 pt client height at 2×. The [grader](../../../../scripts/verify-postcard-motion.py) tracks the orange top edge of the preview below y=275 pt. Its fully open position is 335 pt from the top. A separate backdrop sample above the artwork darkens by 86 red levels on a full presentation and by 51 or 48 during reversal. Both signals must show intermediate values on each leg without a second reversal.

The timestamps measure submitted input and sampled frames. This check does not quantify hardware input latency, display refresh rate or SwiftUI timing parity. Reduce Motion, other display scales and physical input were outside the Mac replay.

## Repeat

Regrade both strips with Python, Pillow and NumPy. For a fresh run use an unlocked 2× Mac, a prepared Rust workspace, Xcode, screen capture and Accessibility access. Keep Postcard in the foreground and leave input idle.

```sh
python3 scripts/verify-postcard-motion.py
cargo build --locked -p glassloom --example postcard
out=$(mktemp -d)
bin="${CARGO_TARGET_DIR:-target}/debug/examples/postcard"
python3 scripts/verify-postcard-motion.py --capture "$bin" "$out/first"
python3 scripts/verify-postcard-motion.py --capture "$bin" "$out/second"
```
