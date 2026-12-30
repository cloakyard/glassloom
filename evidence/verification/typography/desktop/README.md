# Desktop line spacing and glyph fallback

## Layout

Each run measured 11 styles at app text scales of 1, 1.25 and 2. The [probe](../../../../crates/glassloom/examples/typography.rs) collects six prepaint heights per style and scale. The [SwiftUI reference](../native/Reference.swift) checks point sizes and line advances. Wrapping can take more lines on another platform. The test allows less than one device pixel of rounding for the whole block.

| Host | Display | Bounds within tolerance | Other face used | Shaping report |
| --- | ---: | ---: | ---: | --- |
| [macOS 27.3.1](../native/layout.csv) on Apple silicon | 2× | 198/198 | 42/66 | [Mac](mac-glyphs.csv) |
| [Windows 11 Pro ARM64](windows-layout.csv) build 26300.10251 in UTM | 1× | 198/198 | 30/66 | [Windows](windows-glyphs.csv) |
| [Ubuntu 26.10 ARM64](ubuntu-layout.csv) in UTM, Wayland | 1× | 198/198 | 42/66 | [Ubuntu](ubuntu-glyphs.csv) |
| Ubuntu in the same session, X11 via XWayland | 1× | 198/198 | 42/66 | Byte-identical to Wayland |

The Linux renderer previously snapped the line height before multiplying it by the number of lines. For Title 1 at 125%, both Ubuntu runs stopped when a two-line sample took 64 px instead of 65. Five wrapped lines took 160 px instead of 162.5. [Preserving the explicit advance](../../../../patches/zed-linux-text-advance.patch) produced 65 and 163 px. Relative and rem-based leading still use GPUI's original snapping. A separate headless Xvfb run with the Linux test image also passed the 198 checks.

## Reading the glyph reports

The samples cover precomposed and combining Latin, Greek, Cyrillic, Hebrew, Arabic, Devanagari, Japanese, Korean, Thai and a joined emoji. Each ran at three Body sizes and two requested weights. All 66 real samples per run produced positive widths, increasing with scale. Canonically equivalent Latin strings matched within 0.01 logical px. Each emoji shaped to one glyph marked as emoji. No real sample returned glyph ID zero. A different face means the shaper used a font other than the requested primary face.

These diagnostics cannot prove that each displayed glyph is correct. For example, the deliberately unassigned U+0378 returned zero on Windows and Ubuntu, while the Mac produced a nonzero glyph from a different face. GPUI 0.2 exposes the ID through its debug output. The original Ubuntu regular and emphasized Latin samples had identical widths. After [fixing Linux weight selection](../../material-motion/linux/README.md), those widths differed at all three scales and both label masks gained fully covered pixels. All 198 measured heights stayed the same. Additional display scales, automatic desktop text preferences, live assistive technology and other installed font sets remain open.

## Repeat

Run in a signed-in graphical session with the platform [build prerequisites](../../../../docs/integration.md#try-glassloom-03). On Mac, use the following commands. On Windows, build the same example with the windows-glass feature and redirect the executable's output to UTF-8 files.

```sh
cargo run --locked -p glassloom --example typography > layout.csv
cargo run --locked -p glassloom --example typography -- --glyphs > glyphs.csv
```

On Ubuntu in UTM, use the software Vulkan wrapper. In a Wayland desktop with XWayland available, repeat with WAYLAND_DISPLAY unset for the X11 pass.

```sh
scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example typography
program=ports/linux/target/debug/examples/typography
scripts/ubuntu-software-vulkan "$program" > layout.csv
scripts/ubuntu-software-vulkan "$program" --glyphs > glyphs.csv
```

Keep diagnostic output from any session launcher separate from the CSV. Check the glyph report on any host, then compare the layout against SwiftUI on a Mac.

```sh
python3 evidence/verification/typography/desktop/check.py glyphs.csv
xcrun swift evidence/verification/typography/native/Reference.swift layout.csv
```
