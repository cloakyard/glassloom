# Interrupted touch before paint

On macOS 27.3.1 the [mounted control replay](../../../site/scripts/test-contact-motion.mjs)
compares the same synthetic input delivered on time or in a queue just before
paint. [The earlier experiment](../scroll-origins/README.md#when-the-browser-delivers-a-touch-late)
covered 16 ordinary presses and releases. The added cases expose a different
failure. When the browser dispatched a cancellation or lost pointer capture,
the controls used the delivery time for the turn. A cancelled media slider
cleared its thumb but left that same late time on the next grip.

The shared touch observer now carries the interruption time to the active
control. A vertical pan leaving the switch uses the move time. A discarded
slider starts its next grip with a fresh clock. A window change or a DOM
removal has no finger timestamp and still ends the interaction immediately.

## Matched trials per engine

The [traces](timing.json) compare `glassloom-58d06ed987883d41` with
`glassloom-324e001594a64c72` from the extracted development packages.
Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 gave the same counts.
The earlier 16 ordinary trials passed in both packages.

| Control | Added trials | Earlier matches | Revised matches |
| --- | ---: | ---: | ---: |
| Switch | 6 | 0 | 6 |
| Segmented picker | 5 | 1 | 5 |
| Glass button | 5 | 0 | 5 |
| Media slider | 5 | 3 | 5 |
| All trials including ordinary presses | 37 | 20 | 37 |

Each control receives cancellation, lost capture, a second finger, cancellation
followed by a new grip 2 ms later and a new down with the original pointer ID.
The switch also yields to a vertical pan. The picker and switch move before
interruption. The trials check the values listed in the earlier experiment,
pending animation frames and change events. The `up` field gives the time of
the release or interruption in milliseconds and `at` gives the paint time.

For example, cancel a button at 32 ms and paint at 190 ms. The earlier queued
scale was 1.22173 against 1.00006 on time. The revised queued and timely scales
both read 1.00006. This test uses a manual animation clock. It leaves physical
touch, compositor scheduling and browser click synthesis open.

The [opaque showcase](showcase.json) also ran all 29 groups in these three
engines. The Chromium touch-scroll runs preserved the final values, changes,
end events and pan decisions on the 16 starting positions, 16 distances
and 20 general cases. The [consumer checks](../consumer.json) cover the
rendering paths separately. The revised preview ZIP has SHA-256
`ab261e6dc7634ab374a34828351e48432027f7c588f993f46b2b3b0d8d8f93d1`.

## Repeat

Pass unpacked package folders. The second one must pass all cases.

```sh
node site/scripts/compare-contact-motion.mjs "$earlier/glassloom-web" "$current/glassloom-web"
node site/scripts/test-touch-scroll.mjs --origins "$current/glassloom-web"
node site/scripts/test-touch-scroll.mjs --distance "$current/glassloom-web"
node site/scripts/test-touch-scroll.mjs "$current/glassloom-web"
```
