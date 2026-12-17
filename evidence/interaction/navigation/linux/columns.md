# Waypoints on Linux

The native journal exercises two resizable navigation columns, compact destinations and direction changes. The [X11 results](columns.json) cover four scales and the [Wayland results](wayland-columns.json) cover two. Each file records one trace after checking that the 20 accessibility states agree at every scale.

## Replay the journal

Use the prepared Linux test environment with AT-SPI, Pillow, Xvfb, xdotool and ImageMagick. The Wayland run also needs the headless Sway environment used for the table comparison.

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --example waypoints --example fixture_pointer
bin=$PWD/ports/linux/target/debug/examples
run=$(mktemp -d)
mkdir "$run/x11" "$run/resize"
scripts/run-x11-study "$bin/waypoints" ports/linux/waypoints.py Waypoints "$run/x11"
python3 scripts/verify-waypoints.py "$run/x11"

for scale in 1 2
do
    mkdir "$run/home-$scale"
    env -u DISPLAY -u WAYLAND_DISPLAY -u SWAYSOCK HOME="$run/home-$scale" \
        GLASS_SCALE="$scale" GLASS_WAYPOINTS=1 GLASS_FIXTURE_POINTER="$bin/fixture_pointer" \
        dbus-run-session -- ports/linux/capture wayland "$run/wayland/$scale" "$bin/waypoints"
done
python3 scripts/verify-waypoints.py --wayland "$run/wayland"
```

The driver waits for two matching scan lines through the panes. A change in the focus ring alone cannot satisfy the check for pane movement. Every action except the late release must change the previous layout. It retains the first image when the line changes while waiting. The grader separately locates each divider between the flat fills on either side of its focus band. The maximum allowed error is one physical pixel.

Accessibility reports pane widths excluding the rule. The public callback includes it. During the second drag, Escape must undo a preview of 292 points and restore 240 without a callback. Right then commits 248. After mirroring, Left grows the sidebar by eight points. AT-SPI sets the pages pane to 305, which commits 306 including the rule. Pressing 0 during a new drag restores both defaults. Releasing the pointer must leave those values intact. The final Left commits 190 for the sidebar.

## Check sizes across launches

Run these commands with the binaries and scratch directory above. Each scale uses three processes and its own private settings directory. Add `--write` to the verification command to refresh the [X11](x11-persistence.json) or [Wayland](wayland-persistence.json) summary.

```sh
for backend in x11 wayland
do
    python3 scripts/record-waypoints-persistence.py "$backend" "$bin/waypoints" "$run/$backend-sizes"
    python3 scripts/verify-waypoints.py --persistence "$run/$backend-sizes"
done
```

An unchanged reset must cancel a captured drag without moving focus. The next keyboard and accessibility edits store 190 and 306 points including the rules. The second launch restores those preferences, checks both minima at 612 points, collapses to one pane, widens and saves the defaults. The last launch starts with a newer file format. The driver checks the bytes after an accessibility edit.

## Check focus with Orca

To include speech, set `export GLASS_WAYPOINTS_ORCA="$(command -v orca)"` **before** the journal runs above. Run one session at a time with English labels. On Wayland the reader uses a private Xvfb display for XKB while Waypoints stays on Sway. Leave this variable unset to check focus, callbacks and geometry without a reader.

```sh
python3 scripts/verify-waypoints.py --speech "$run"
```

The [Orca record](column-speech.json) contains the phrases generated during each action. The grader checks both dividers, six compact navigation actions and the mirrored divider against the AT-SPI focus and screenshots at 1× and 2× on both backends. For example, after collapse Orca should name Coast. It should then name Low tide and the Pages for Low tide return button. A generic Journals button or a correct label in a later action fails the check. Orca may also echo keys or name the frame. The recording does not include audio.

Orca 48.1 reads the role of a focused separator without speaking its numeric value. The splitter keeps its name and AT-SPI Value interface and adds a polite status for a committed size. The grader checks five sizes against the measured panes in each run. The pointer release reports 205 points, the arrow 247, the mirrored arrow 213, the AT-SPI change 305 and the next arrow after reset 189. A missing, duplicate or wrong-pane announcement fails. The remaining 15 actions per run must produce no size announcement, including the cancelled drag, reset and late release.

## Repaint after a resize

```sh
scripts/run-x11-study "$bin/waypoints" ports/linux/waypoints_resize.py Waypoints "$run/resize"
python3 scripts/verify-waypoints.py --repaint "$run/resize"
```

The [resize observations](repaint.json) cover ten cycles between 480 and 840 points at each scale on Xvfb with software Vulkan. The probe reads a scan line from the resized X11 window and samples the fills at 20, 280 and, when wide, 830 points. It requests the next size only after all the samples match. It sends no intervening input. The first read on every expansion showed the previous two fills and a black right edge. All expansions recovered. The maximum observed wait was 488 ms for an expansion and 787 ms for a shrink. These durations include scheduling and readback. They do not measure physical display latency or guarantee that every pixel was presented.

## Interrupted touch

```sh
scripts/compare-touch-wayland --navigation
scripts/compare-touch-x11 --navigation
```

The [Wayland](wayland-touch.json) and [X11](x11-touch.json) traces use simulated samples through the respective contact mappers in live GPUI windows. Each records the leading edge of every painted pane and the running callback count. A missing pane has a null edge. X11 checks each scale against the recorded Wayland trace. In 22 states, only three gestures may commit. A second contact, collapse, cancellation and changing the host widths must all discard the active preview.
