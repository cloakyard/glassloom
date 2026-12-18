# Linux desktop preferences

Glassloom's development renderer reads the desktop color scheme and animation setting before opening the first window. The [color scheme patch](../../../../patches/zed-linux-appearance-startup.patch) and [motion patch](../../../../patches/zed-linux-system-motion.patch) use the same XDG Settings listener for startup and live changes. The two reads share a 100 ms wait per display connection. A slow response can arrive after launch and redraw a window. A missing portal leaves a fresh process in light mode with app and control motion settings intact.

## Window appearance

In the [original dark X11 capture](../textures/linux/dark-x11-1-initial.png), the Layers button was light even though the portal had confirmed dark mode. In four more [baseline launches](before.json) at [573988bb](https://github.com/cloakyard/glassloom/commit/573988bbe5525a6fd367b3818038f354a1f3712d), GPUI drew twice in light mode before drawing in dark mode. All four first nonblack window samples already looked dark. A screenshot alone would have missed these early draws.

The [32 new launches](results.json) used Mesa llvmpipe on Xvfb with Openbox and headless Sway at 1× and 2×. Each desktop ran the following cases with both a live glass surface and an opaque surface.

| Portal at launch | Windows | Expected result |
| --- | ---: | --- |
| Light | 8 | Light from the first draw |
| Dark | 8 | Dark from the first draw |
| Suspended after confirming dark | 8 | Draw in light mode while suspended, then change to dark without relaunching |
| No session bus for the app | 8 | Draw the light fallback without a desktop reply |

For the 24 connected cases the driver opened Layers → Style → Weight and checked AT-SPI focus on Fine. It switched the desktop theme twice without sending input to the window, then pressed Return. Each selection produced exactly one Fine command. The [grader](../../../../scripts/verify-menu-appearance.py) checks every render receipt, the first nonblack sample, the settled trigger, late recovery when applicable and all three open states. It compares full-window RGB hashes with the cursor-free X11 rest and grandchild images at the corresponding scale in the [live](../tree/previews/linux) and [opaque](../finish/linux) studies. The final command is checked through the app log.

## Reduced motion

The [light](../../activity/system-motion/light/results.json) and [dark](../../activity/system-motion/dark/results.json) replays used the GTK portal's `org.gnome.desktop.interface enable-animations` setting. The effective preference combines desktop and app requests. A control can suppress its own motion independently.

Each [strip](../../activity/system-motion/dark/wayland-2.png) shows three samples per row, about 180 ms apart. The first row starts with animations off. The next two rows resume and stop from the desktop. Rows four and five request reduced motion in the app, then enable desktop animations. Row six clears the app request. Rows seven and eight stop and resume the two controls locally. The last row disables desktop animations again.

Across eight windows, all 48 still states matched the earlier [local override](../../activity/linux/light/x11-1/reduced-0.png) for the corresponding scale, appearance and backend. Both bar and spinner changed in all 24 moving states. Enabling desktop animations while the app requested reduced motion caused no extra view render between samples. AT-SPI continued to expose both progress bars as indeterminate and both gauges at 50%.

## Reproduce

Run the live checks on a Docker host. Each capture uses a private D-Bus session. The late case suspends and resumes the portal process in that session.

```sh
./scripts/compare-linux --menu --appearance target/menu-appearance
for theme in light dark; do
    GLASS_APPEARANCE=$theme ./scripts/compare-linux --indicators --system-motion "target/system-motion/$theme"
done
```

Run `./scripts/check-preview` to regrade the saved evidence. The tests measure application renders and sampled window pixels. Presentation latency, physical GPUs, non-GTK settings providers and the effect on every individual animated control still need separate checks.
