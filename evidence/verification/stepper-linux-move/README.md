# Linux stepper interruption and arrow rendering

The [Linux stepper driver](../../../ports/linux/stepper.py) now widens the window from 360 to 440 logical pixels while a pointer is down. AT-SPI reports that the Quantity spin button moves from (170, 88) to (210, 88), with its size fixed at 20 × 24. The driver moves the held pointer onto the relocated upper arrow, waits beyond the 500 ms first repeat deadline, releases and clicks the lower arrow.

The first press changed 12 to 14. All eight runs kept 14 through the hold and release. The new click changed 14 back to 12. Both builds include the relocation fix in `107878295`. The comparison isolates the subsequent change to retain the arrow paths during stationary paints.

| Compositor and scale | Hold before path reuse | Hold with path reuse | Identical window captures |
| --- | ---: | ---: | ---: |
| X11 1× | 757 ms | 752 ms | 7/7 |
| X11 2× | 754 ms | 752 ms | 7/7 |
| Wayland 1× | 754 ms | 756 ms | 7/7 |
| Wayland 2× | 752 ms | 762 ms | 7/7 |

The [recorded results](results.json) include each hold, the 19 existing state checks per configuration and the number of changed RGB pixels in the button and window. The seven standard frames cover rest, restored focus, accessibility and keyboard handoffs, Escape, crossing the seam and reaching the lower limit. The resize test uses AT-SPI bounds and values. It does not measure pixels during resize or frame latency.

## Environment and reproduction

On 28 December 2026 the pinned Linux ARM64 container ran Debian 13, Mesa llvmpipe with LLVM 19.1.7, Xvfb with Openbox and Sway. Input used xdotool on X11 and a virtual pointer and wtype on Wayland. This run covers light appearance and software Vulkan. Dark appearance, touch, physical GPUs and Apple visual fidelity remain outside this comparison.

Run the same updated driver on both revisions. The baseline used the stepper from `0b3eabc8f`. The second build used Git blobs `7f44275d05` for `stepper.rs` and `0c1c5da4e4` for `stepper_arrows.rs`. Keep the two output directories separate and run the [comparison](compare.py) with Python, NumPy and Pillow.

```sh
# Baseline build with the updated ports/linux/stepper.py
scripts/compare-linux --stepper "$PWD/target/stepper-before"
# Build with arrow path reuse
scripts/compare-linux --stepper "$PWD/target/stepper-after"
python3 evidence/verification/stepper-linux-move/compare.py \
  target/stepper-before target/stepper-after
```

The second build also passed 475 Linux library tests, including 11 stepper tests, and three Aperture tests. The touch_edit example compiled with zero tests.
