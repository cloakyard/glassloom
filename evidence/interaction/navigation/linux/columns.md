# Waypoints on X11

The native journal exercises two resizable navigation columns, compact destinations and direction changes. The example uses the same splitters as the workspace. The [results](columns.json) record one accessibility trace after checking that the four scales agree.

With the Linux port prepared, run the following in the Linux test environment with Xvfb, xdotool, ImageMagick, AT-SPI and Pillow.

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --example waypoints
run=$(mktemp -d)
scripts/run-x11-study ports/linux/target/debug/examples/waypoints ports/linux/waypoints.py Waypoints "$run"
python3 scripts/verify-waypoints.py "$run"
```

The grader compares each divider with a horizontal scan through the rendered panes. It locates the center of the focus band when the splitter has keyboard focus. The allowed difference is one physical pixel. The accessibility value excludes the divider. The public width callback includes it. Moving the pointer during the second drag previews a width of 292 points. Escape must restore 240 without a callback. Right commits 248. In the mirrored layout Left grows the sidebar by eight points.

The output describes settled frames. An earlier capture at 2× showed a black extension while widening from 480 to 840 points. The driver now retains the first incomplete sample if the right edge is black and waits for paint before sending another event. The repeat finished without an incomplete sample. This test cannot establish frame latency or hardware performance.
