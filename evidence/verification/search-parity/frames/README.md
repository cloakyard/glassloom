# Search button bounds in WKWebView

To center the compact Search bar, set its inline position in layout. A transformed ancestor can make the button’s accessibility frame extend into the tab row on iOS and iPadOS 27.3. In this fixture, CSS `zoom` preserved the enlarged button’s visible bounds and gave XCTest an accurate target. The examples below assume that the container fills the viewport.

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

These bottom insets are 32 px divided by the host zoom. If a larger bar is unnecessary, omit `zoom` and set `bottom: 32px`. Keep the button’s accessible label. Hiding its decorative span had no measurable effect on the frame.

## Comparison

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

## Named activation and software keyboard

For the CSS zoom case XCTest tapped Search by name, resolved the “Find places” search field by label and pressed its accessibility frame center. The page required trusted touch events on the trigger and input. XCTest waited for the software keyboard, entered `lake`, tapped the keyboard's Search action and waited for the original trigger to become hittable again. The [grader](../../../../scripts/check-webkit-search-frames) checks the four input events and submission independently, including the keyboard accessory in the viewport calculation.

Both runs kept an 8 pt gap between the field and visible viewport bottom at all five samples. The selected, focused, typed and restored accessibility edges matched the DOM within 1 pt. Each run restored focus to Search, its original frame and the full viewport after submission.

A direct XCTest `tap()` on the expanded field was unreliable in preliminary trials. On iPhone the pointer landed about 5 pt inside the top left of the bounding rectangle and missed the rounded input. On iPad no keyboard appeared in that trial. The recorded test therefore requests the center of the expanded field and rejects a pointer that misses the input. The initial Search activation still uses `tap()` on the named button, without a coordinate override.

The host technique is scoped to these compact portrait layouts. The comparison does not cover VoiceOver navigation, pinch zoom, physical input, rotation or other engines. No framework transforms were removed.

## Repeat

Build the portable package from the repository root and run the check with XcodeGen and iOS 27.3 installed. It creates, tests and deletes one temporary simulator at a time.

```sh
work=$(mktemp -d)
node ports/web/build.mjs "$work/current"
python3 scripts/check-webkit-search-frames "$work/current" "$work/results"
```

For an offline replay with Python 3.10 or later, run these checks.

```sh
python3 scripts/check-webkit-search-frames --check-recorded
python3 -m unittest scripts.test_webkit_search_frames
```
