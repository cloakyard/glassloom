# Scrolling from a control

Start on the off switch thumb, the selected middle segment or the slider
thumb at 50%. Hold for 80 or 720 ms, drag up 148 CSS pixels, pause for
550 ms and release. The [Web replay](../../../site/scripts/test-touch-scroll.mjs)
sends touch input through Chromium on macOS. The browser arbitrates scrolling.
The [native runs](../../interaction/apple-27/catalog/scroll-tracking/) use
XCTest with SwiftUI in the iPhone and iPad simulators.

| Start | Hold | iPhone, pt | iPad, pt | Earlier Web, px | Current Web, px | Current value after lift |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Switch thumb | 80 ms | 138 | 131 | 137 | 137 | Off |
| Switch thumb | 720 ms | 0 | 0 | 137 | 0 | On |
| Selected segment | 80 ms | 138 | 131 | 136 | 136 | Mid |
| Selected segment | 720 ms | 0 | 0 | 137 | 0 | Mid |
| Slider thumb | 80 ms | 0 | 0 | 133 | 0 | 50 |
| Slider thumb | 720 ms | 0 | 0 | 133 | 0 | 50 |

The [earlier build](before.json) scrolled on every upward drag. The
[packaged build](chromium.json) kept all four drags that stayed with the
native control. The held switch activated once at lift. A tap reset it.
All three controls then accepted a rightward drag and returned to their
starting values on the leftward drag.

## Starting on the slider track

The supplemental [SwiftUI timing runs](../../interaction/apple-27/catalog/scroll-timing/)
also start three quarters of the way along the rail. Chromium moved the
page 136 px on a quick swipe over the plain slider and 137 px over the
media slider. A long hold kept both pages still. The plain slider stayed
at 50 throughout. The media timeline previewed 75 on press, then restored
50 on scroll cancellation or lift. Neither emitted a change. A Web grip
can begin and end without a value edit.

## Movement timing

The [Web consumer tests](../../../site/scripts/test-contact-consumer.mjs)
also reconstruct 176 upward contacts from the iPhone and iPad timing and
speed runs. They put the recorded 1, 10 and 17 pt timestamps into one
delayed pointer event, rounding to microseconds. Chromium, Firefox and
WebKit agreed with all 176 scroll decisions and final bindings on the
unpacked preview. This checks delayed event handling. The separate
20-case Chromium run above checks actual browser scrolling.

## Replay

Run from the repository root with the site dependencies and Playwright
browsers installed. The optional directory contains the unpacked
`glassloom-HASH` module directory. Omit it to build the current source.

```sh
node site/scripts/test-touch-scroll.mjs "$unpacked/glassloom-web" > target/scroll-web.json

archive=evidence/interaction/apple-27/catalog/scroll-timing
python3 scripts/review-scroll-tracking.py "$iphone_run" "$ipad_run" \
  --timing "$archive/iPhone.json" "$archive/iPad.json" \
  --speed "$archive/iPhone-speed.json" "$archive/iPad-speed.json" \
  --web target/scroll-web.json --previous evidence/web/scroll-tracking/before.json \
  --output target/scroll.html
```

Use the original [screenshot runs](../../../reference/catalog/README.md#vertical-scrolling-and-control-tracking)
for the two positional arguments. The device and appearance selectors
change the SwiftUI reference. Both Web builds use Chromium 161.0.8219.4.
The readings compare page travel in each platform’s logical units. They
do not measure physical gesture latency or identical scroll distances.

The two-finger trials reached 5× zoom on the switch and picker. Chromium
stayed at 1× on the range, including in a separate unmounted range trial.
Glassloom left all three pinch gestures uncancelled. This run does not
establish range zoom support, Safari touch behavior or hardware delivery.
