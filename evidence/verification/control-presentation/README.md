# Changing desktop presentation while a row has focus

Glassloom 0.3, macOS 27.3.1 (26C91), 2× display, active GPUI windows in Aqua and Dark Aqua. Increase Contrast, Reduce Motion and Reduce Transparency were off. Each run kept the same window and changed `GlassControlPresentation` between input events.

| Window | AppKit selection | Down in Touch | Up in Desktop | Desktop row | Touch row |
| --- | --- | --- | --- | ---: | ---: |
| Table | Cascade | Dawn | Cascade | 24 pt | 44 pt |
| Sidebar list | Saved | Local | Saved | 32 pt | 44 pt |

Each run captured the initial window, selected a row through the in-process AppKit accessibility interface, applied Touch, dispatched Down, restored Desktop, dispatched Up and applied Touch again. The probe dispatched keystrokes through GPUI and waited 250 ms after each change.

All 28 frames passed the host selection and accessibility checks. The container and all 13 table or 4 list row identities survived each run, including offscreen table rows. The 166 visible row bounds include the final table row clipped to 15 pt in Desktop and 39 pt in Touch. The table header changed from 28 to 44 pt. Both sidebar section headings took one row each.

For all 24 focused selections, the painted top and bottom matched the accessibility frame. The verifier samples a vertical strip at x = 500 pt for the table or x = 170 pt for the sidebar, below the 32 pt window title and the table's 64 pt toolbar. The initial frames showed no active blue selection. All eight returns to a previous selection and profile matched the entire earlier window pixel for pixel in RGB.

These checks cover settled frames and row focus. They do not measure transition timing or exercise a physical keyboard, touchscreen, mouse, VoiceOver speech, tab drags, slider pickup, navigation link targets or other platforms.

## Replay

From the repository root, with NumPy and Pillow installed, run `python3 scripts/verify-control-presentation.py`. Each subdirectory includes the window captures, conditions, host input log and AppKit snapshots.

To record again on a prepared Mac, use a 2× display with the default blue selection and keep the probe in front.

```sh
cargo build --locked -p glassloom-probe
probe="${CARGO_TARGET_DIR:-target}/debug/glassloom-probe"
out=$(mktemp -d)
for theme in light dark; do
  for control in table sidebar; do
    dir="$out/$control/$theme"
    mkdir -p "$dir"
    "$probe" "--profile-$control" "$dir" "$theme" >"$dir/inputs.log" 2>&1
  done
done
python3 scripts/verify-control-presentation.py "$out"
```
