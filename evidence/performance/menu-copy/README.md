# Sharing a menu during a repaint

Cloning a retained `GlassMenu` now shares its command tree. Appending a row to a copy detaches only the current level. The next repaint can still disable an invalidated snapshot without changing the owner’s commands. This matters for menus that stay open as a pointer moves or a camera disconnects.

## Measurements

On an Apple M2 Max running macOS 27.3.1, the [public API probe](bench.rs) measured the time to clone and drop a menu, edit a copy, or build and drop a new menu. A group is one submenu row followed by its own children. The 16-group case has 16 parents and 512 children.

| Menu | Snapshot allocations | Snapshot time (ns) | Append to a copy (ns) | Fresh construction (ns) |
| --- | ---: | ---: | ---: | ---: |
| 3 commands | 1 → 0 | 50.37 → 18.91 | 94.09 → 75.72 | 149.01 → 150.10 |
| 64 commands | 1 → 0 | 331.01 → 18.83 | 452.18 → 275.71 | 2,316.98 → 1,896.54 |
| 8 groups of 8 | 9 → 0 | 538.40 → 18.76 | 610.17 → 93.93 | 2,246.44 → 2,373.29 |
| 16 groups of 32 | 17 → 0 | 3,221.44 → 19.20 | 3,263.32 → 119.70 | 14,756.95 → 15,171.21 |

The largest copy previously requested 46,464 bytes. It now requests zero. Appending a disabled row to that copy requests 1,400 bytes across two allocations, down from 49,280 bytes across 18. Construction adds one shared owner per list. The nested examples took about 3–6% longer to build from scratch. Keep a menu around when its commands stay the same.

These are isolated CPU measurements. They include allocator counters, destruction and callback handles, and exclude text layout, drawing, presentation and input latency. Requested bytes are cumulative across allocations, including growth of a vector. They do not measure peak resident memory.

## Repeat the comparison

The [before samples](before.csv) use `894a5b082` and the [after samples](after.csv) use the menu implementation in `54777997d`. Both used Rust 1.101.0 with package optimizations and development dependencies. Run the following in each prepared checkout, with `PROBE` set to the absolute path of this directory’s `bench.rs`.

```sh
(
  set -eu
  file=crates/glassloom/examples/menu_copy_probe.rs
  test ! -e "$file"
  cp "$PROBE" "$file"
  trap 'rm -f "$file"' EXIT
  CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 cargo build --locked \
    -p glassloom --example menu_copy_probe --config 'profile.dev.package.glassloom.opt-level=3'
  "${CARGO_TARGET_DIR:-target}/debug/examples/menu_copy_probe"
)
```

Alternate the two binaries for five launches each. Each launch warms every case and reports the median per operation over 11 batches. The table takes the median of those five medians. Run `python3 evidence/performance/menu-copy/verify.py` to check the saved counts and reproduce the table timings. There is no machine-specific timing threshold.
