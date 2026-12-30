# Search button bounds in WKWebView

The Search button in `glassloom-984ea35dee8773e1` kept every accessibility edge within 1 pt of its visible face across eight host layouts and a return to the original scale and translation. The compact button still lifts under a held touch.

| Simulator | Visible face | Earlier XCTest frame | Current frame before and after drag | Peak face scale |
| --- | ---: | ---: | ---: | ---: |
| [iPhone 17](return/iPhone-17.json) | 77.5 × 77.5 pt | 247 × 97 pt | 78 × 78 pt | 1.279× |
| [iPad A16](return/iPad-A16.json) | 124 × 124 pt | 290 × 248 pt | 124 × 124 pt | 1.278× |

On the transformed host, [XCTest](../../../../reference/search-web/SearchFrameTests.swift) pressed the center of the named Search button for 0.32 seconds and dragged out to the middle of the screen. The [page](../../../../reference/search-web/SearchFrame.mjs) sampled the width of the glass face relative to the button from trusted touch down through release and settling. Both runs returned to tabs without activating Search. XCTest measured the accessibility frame before the press and after settling. The intermediate samples measure only the visible lift.

After the other layouts, XCTest returned to the transformed host, activated Search by name, tapped the center of the expanded field, typed `lake` and submitted it with the software keyboard. Both runs preserved 8 pt of clearance at each keystroke and submission. The bar restored focus, its original bounds and the full viewport. These portrait simulator checks do not cover VoiceOver, physical input, rotation, split keyboards or pinch zoom.

## Isolating the oversized target

On December 30, 2026, an Apple M2 Max running macOS 27.3.1 (26C91) and Xcode 27.3 ran the WebGL 2 fixture on iOS and iPadOS 27.3 (24C64) simulators. With `glassloom-9cca15fa4e3f2d93`, the [iPhone 17](inner/iPhone-17.json) and [iPad A16](inner/iPad-A16.json) each ran 12 variations. A host that scaled and translated the bar exposed a 247 × 97 pt Search target on iPhone and 290 × 248 pt on iPad. Its visible face was 77.5 pt square and 124 pt square, respectively.

Removing the inner scale at rest brought the accessibility edges within 1 pt of the button without moving the host. Removing the bar's translation, hiding the SVG, adding `translateZ(0)` to the button or using `clip-path` left the frame too large. Clipping overflow and paint containment also corrected the frame, but could cut off the expanding glass. The [Search rule](../../../../ports/web/editor.css) now defaults the button face to `scale: none`. The [button spring](../../../../ports/web/button.mjs) still sets `--gl-scale` during interaction and removes it at rest.

## Centering with layout

To center the compact Search bar, set its inline position in layout. CSS `zoom` also preserves the enlarged button’s visible bounds. The examples below assume that the container fills the viewport.

```css
.search-host {
  position: fixed;
  width: 304px;
  left: calc(50% - 152px);
  bottom: 25.6px;
  zoom: 1.25;
}
@media (min-width: 700px) {
  .search-host {
    width: 360px;
    left: calc(50% - 180px);
    bottom: 16px;
    zoom: 2;
  }
}
```

These bottom insets are 32 px divided by the host zoom. If a larger bar is unnecessary, omit `zoom` and set `bottom: 32px`. Keep the button’s accessible label. Adding `aria-hidden` to the decorative span had no measurable effect on the frame.

## Earlier comparison

On December 29, 2026 an Apple M2 Max on macOS 27.3.1 (26C91) ran Xcode 27.3 with iPhone 17 and iPad A16 simulators on iOS and iPadOS 27.3 (24C64). Each WKWebView loaded the WebGL 2 package `glassloom-066328ab721bf001`. The [eight layouts](../../../../reference/search-web/SearchFrame.mjs) use the same [button and SVG](../../../../reference/search-web/SearchScale.html). The [XCTest](../../../../reference/search-web/SearchFrameTests.swift) queried the Search button by its accessible name at rest. Entries show the DOM width followed by the XCTest width in points.

| Host layout | [iPhone 17](iPhone-17.json) | [iPad A16](iPad-A16.json) |
| --- | ---: | ---: |
| Scale and translate | 77.5 / 247 | 124 / 290 |
| Same with the inner span hidden from accessibility | 77.5 / 247 | 124 / 290 |
| Center in layout | 62 / 62 | 62 / 62 |
| Increase layout width to 380 or 720 px | 62 / 62 | 49 / 49 |
| Scale from bottom left | 77.5 / 147 | 124 / 678 |
| Translate only | 62 / 214 | 62 / 242 |
| Scale from bottom center | 77.5 / 100 | 124 / 318 |
| Center in layout and use CSS zoom | 77.5 / 78 | 124 / 124 |

The wider iPad layout crossed the 700 px breakpoint and switched to a 49 × 44 pt trigger. Increasing width alone changes layout. For the enlarged compact buttons the combined transform and CSS zoom produced identical DOM rectangles. The scale-only and translate-only cases each reproduced the inflated frame. These comparisons isolate an association with transformed ancestors in this fixture. They do not identify a particular WebKit implementation error.

### Named activation and software keyboard with zoom

For the CSS zoom case XCTest tapped Search by name, resolved the “Find places” search field by label and pressed its accessibility frame center. The page required trusted touch events on the trigger and input. XCTest waited for the software keyboard, entered `lake`, tapped the keyboard's Search action and waited for the original trigger to become hittable again. The [grader](../../../../scripts/check-webkit-search-frames) checks the four input events and submission independently, including the keyboard accessory in the viewport calculation.

Both runs kept an 8 pt gap between the field and visible viewport bottom at all five samples. The selected, focused, typed and restored accessibility edges matched the DOM within 1 pt. Each run restored focus to Search, its original frame and the full viewport after submission.

A direct XCTest `tap()` on the expanded field was unreliable in preliminary trials. On iPhone the pointer landed about 5 pt inside the top left of the bounding rectangle and missed the rounded input. On iPad no keyboard appeared in that trial. The recorded test therefore requests the center of the expanded field and rejects a pointer that misses the input. The initial Search activation still uses `tap()` on the named button, without a coordinate override.

That earlier host comparison retained the original framework transforms.

## Repeat

Build the portable package from the repository root and run the check with XcodeGen and iOS 27.3 installed. It creates, tests and deletes one temporary simulator at a time.

```sh
work=$(mktemp -d)
node ports/web/build.mjs "$work/current"
python3 scripts/check-webkit-search-frames "$work/current" "$work/results"
```

To reproduce the 12 diagnostic variations on the earlier package, use the same work directory and the current test harness.

```sh
mkdir "$work/base"
git archive 128822e4d LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work/base"
node "$work/base/ports/web/build.mjs" "$work/original"
python3 scripts/check-webkit-search-frames --isolate "$work/original" "$work/inner"
```

For an offline replay with Python 3.10 or later, run these checks.

```sh
python3 scripts/check-webkit-search-frames --check-recorded
python3 -m unittest scripts.test_webkit_search_frames
```
