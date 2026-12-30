# Moving default glass in three directions

The [earlier study](../fractional/README.md) found a half-point discrepancy on dark gray. Moving each lens in all three directions revealed the strongest effect when the lens crossed the vertical color boundary. **All three dark backgrounds missed the horizontal half-point comparison.** None missed the vertical comparison. A correction specific to gray would miss the pattern.

## What changed with direction

Each cell counts the half-point changes closer to the signed SwiftUI change than to zero. The [grader](../../../../scripts/verify-default-sweeps.py) compares the same 120 × 104 pt crop, including rim and shadow, on the original 2× grid. Each Windows pixel covers four reference samples. The motion starts at zero, reverses at +2 and −2 pt and returns to zero. Diagonal motion advances by the same distance on both axes.

| Appearance and backdrop | Horizontal | Vertical | Diagonal |
| --- | ---: | ---: | ---: |
| Light gray | 16/16 | 16/16 | 16/16 |
| Light plum and amber | 0/16 | 16/16 | 16/16 |
| Light teal and cream | 16/16 | 16/16 | 16/16 |
| Dark gray | 0/16 | 16/16 | 14/16 |
| Dark plum and amber | 0/16 | 16/16 | 16/16 |
| Dark teal and cream | 0/16 | 16/16 | 16/16 |

The two comparisons below use the same images. The second averages the four sRGB samples per channel in each 1× pixel without rounding. This removes spatial detail Windows cannot represent at 96 DPI. It gives a diagnostic for sampling loss, while the original comparison stays in force. The test cannot distinguish horizontal motion from crossing the color boundary because every split is vertical.

| Among intervals where SwiftUI moved | ¼ pt | ½ pt | 1 pt |
| --- | ---: | ---: | ---: |
| Closer to SwiftUI than to zero on the original grid | 0/288 | 222/288 | 144/144 |
| Closer after averaging each 1× pixel | 266/288 | 288/288 | 144/144 |

At ¼ pt SwiftUI moved on only half the commands. Glassloom had 17 distinct positions where SwiftUI had nine. Every nonzero reference change was better predicted by Glassloom than by a stationary lens. That weaker comparison can pass even when the change is too small. The [full results](results.json) include gain, relative error and the original stationary phases. These measurements do not resolve the [dark rim discrepancy](../coarse-rim/README.md).

The [resolution analysis](resolution/README.md) separates squared error caused by the 1× grid from the difference that remains on that grid. Across the 66 half-point misses the grid accounts for 80.73% of total error. Of the remaining error, 97.12% falls within the two rim bands or where the moving edge crosses a sample.

## Reading the Windows desktop while the lens moves

On December 30, 2026 the Windows 11 ARM64 guest ran in UTM at 96 DPI on Red Hat VirtIO GPU with Neptune. All 198 settled poses matched a second full-client read after at least 80 ms and a compositor flush. In each of six appearance and direction configurations the [driver](../../../../ports/windows/shape_fractional.py) then sent C key events from a separate thread at 30, 60, 60 and 30 Hz. The reader sampled the visible client continuously with BitBlt, without a compositor wait during a sweep. The foreground check ran before each command.

| Requested rate | Changes seen | Client reads | Key interval p95 | Poll interval p95 | Command to first observed matching pixels p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30 Hz | 376/384 | 1,141 | 34.18 ms | 18.59 ms | 31.60 ms |
| 60 Hz | 346/384 | 592 | 17.30 ms | 16.98 ms | 25.21 ms |

Times are medians of the 12 individual sweep p95s at each rate. All 1,733 reads matched the entire settled client for the observed tag. Every final pose survived a separate settled check. The observer sometimes took longer than a refresh to poll. The last column excludes unobserved positions. Polling misses, key scheduling and guest compositor delays can all affect these measurements. They do not establish frame loss, scanout timing, touch latency or presentation parity. The host also ran headless browser checks during the study.

## Reproduce

The SwiftUI reference ran on an M2 Max with macOS 27.3.1 (26C91) at 2×, Aqua and Dark Aqua, standard contrast, transparency and motion. The active window settled for 400 ms at each step after an outward and return warmup. The [manifest](capture.json) retains clocks, tags and hashes. The default x, y, xy order reuses the [archived reference](../fractional/capture.json) and requires the new Windows crops to match that earlier run byte for byte. The two other orders store one lossless row per distinct pose. Run from the repository root with NumPy and Pillow.

```sh
python3 scripts/test_default_sweeps.py
python3 scripts/verify-default-sweeps.py
```

For new captures, compile the [reference](../../../../reference/interaction/ShapeReference.swift) and record the two additional directions on the Mac. Keep the left of the screen free.

```sh
out=$(mktemp -d "$PWD/target/sweeps.XXXXXX")
xcrun swiftc reference/interaction/ControlRecording.swift reference/interaction/ShapeMotion.swift \
  reference/interaction/ShapeReference.swift -target "$(uname -m)-apple-macos26.0" -o "$out/native"
for first in y xy; do
  for theme in light dark; do
    dest="$out/apple/$first/$theme"
    mkdir -p "$dest"
    "$out/native" "$dest" "$theme" --fractional "--first-$first"
  done
done
scripts/build-windows-arm64 -o "$out/shapes.zip" shapes
```

Extract the executable in the Windows checkout. With Pillow installed and the desktop unlocked, run the following command. The driver temporarily changes app appearance and restores it on exit.

```powershell
python ports/windows/shape_fractional.py .\shapes.exe windows --matrix
```

Copy the resulting windows directory under the Mac output directory. Pack into a new location, then regrade the packed data.

```sh
python3 scripts/verify-default-sweeps.py --pack "$out" --folder "$out/graded"
python3 scripts/verify-default-sweeps.py --folder "$out/graded"
```
