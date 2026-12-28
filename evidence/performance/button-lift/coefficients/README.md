# CPU cost of catching a moving button

The [Rust button](../../../../crates/glassloom/src/button/pressure.rs) computes the loading factor and residual grip once at contact. The same storage holds the release spring after lift. The controller stayed at 88 bytes on this Mac. A sample requested before the release still reconstructs the original press.

Once the load reaches 40, the unfilled fraction is below 2⁻⁵⁷. The rise and the rise with the catch both round to one in double precision. Paint can skip the catch at that point. Inherited velocity still moves the face and the original settling rule still determines whether to request another frame. Input events always evaluate the full derivative, including when a new touch catches the plate during compression.

## Results

Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0, December 29, 2026. The [CPU fixture](../cpu.rs) replayed a synthetic 120 Hz clock with 24,000 sequences per timed batch. It alternates which implementation runs first and discards two warmup pairs. Times are median nanoseconds per sequence. Savings use the median percentage across 20 pairs per row.

| Run | Contact | Before | After | Time saved | Faster pairs |
| --- | --- | ---: | ---: | ---: | ---: |
| [First](first.txt) | Hold until settled | 334.66 | 313.14 | 5.7% | 19/20 |
| [Repeat](second.txt) | Hold until settled | 333.16 | 315.29 | 6.1% | 20/20 |
| [First](first.txt) | Two quick re-grips and hold | 1,397.28 | 1,221.92 | 12.4% | 20/20 |
| [Repeat](second.txt) | Two quick re-grips and hold | 1,393.67 | 1,224.06 | 12.2% | 20/20 |

Each re-grip follows a release by 1.2 ms. This measures the CPU work of the pressure controller alone. Drawing, GPU presentation, event dispatch and physical touch latency are outside this test.

The [event replay](../work.rs) compared the checkout with `05329b308` at 60 and 120 Hz. It includes 324 previously recorded SwiftUI iOS and iPadOS 27.3 simulator contact sequences and seven synthetic cases. All 119,822 ticks matched bit for bit for the drawn height and the double-precision position and velocity. The 1,406 turn samples and 662 request-count records also matched exactly. The [rapid tap width differences against SwiftUI](../../../interaction/apple-27/buttons/retaps/holdout/README.md) remain.

## Reproduce

From the repository root, regrade both timing files or compile the before and after versions with a local Git history. The two replay outputs must match, including all hold and release counts.

```sh
d=evidence/performance/button-lift
python3 "$d/coefficients/check.py"
work=$(mktemp -d)
cp "$d/cpu.rs" "$d/work.rs" crates/glassloom/src/spring.rs "$work/"
git show 05329b308:crates/glassloom/src/button/pressure.rs > "$work/old.rs"
cp crates/glassloom/src/button/pressure.rs "$work/new.rs"
python3 -c 'import runpy, sys; print(runpy.run_path(sys.argv[1])["recorded_contacts"](include_holdout=True))' "$d/measure.py" > "$work/events"
(
  cd "$work" || exit 1
  rustc --edition 2024 -O cpu.rs -o cpu
  ./cpu
  for version in old new
  do
    cp "$version.rs" pressure.rs
    rustc --edition 2024 -O work.rs -o work
    ./work < events > "$version.output"
  done
  cmp old.output new.output
)
```
