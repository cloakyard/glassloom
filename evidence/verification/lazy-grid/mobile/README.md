# Editing a grid with the software keyboard open

In portrait on the [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) simulators, both drafts stayed intact through each change in lane count. Each device ran the [packaged Web grid](../../../../reference/search-web/LazyGrid.html) in WKWebView on the 27.3 runtime, with Xcode 27.3 on December 29, 2026. The package contained `glassloom-fc7b7401e524eb8c`.

The fixture lays out 10,000 records in four lanes. [XCTest](../../../../reference/search-web/LazyGridTests.swift) taps Name at index 12 and types `a`. That edit narrows the grid to two lanes. Without a second tap, typing `b` must produce `ab` in Name. Tapping City and typing `c` restores four lanes. The test repeats with the scroll axis horizontal. Each trace records three edits per axis after three animation frames, including the last touch on the edited field, the trusted input event flag, current focus, both boxes relative to the grid, values and scroll offset.

XCTest checks that both fields are hittable with the keyboard open after each reflow. The first phone runs stalled before typing because a bilingual keyboard introduction covered another tip. The test now handles the frontmost Continue button first. Keyboard accessories changed the layout viewport height while typing, so the check uses the model width, display scale and space required for the fixture. It measures field visibility inside the grid. Physical-device keyboard behavior, typing latency and screen reader announcements still need separate tests.

## Replay

Run from the repository root. The first command grades both recordings offline. The second needs XcodeGen, the matching simulator runtime, an extracted preview containing `SHA256SUMS` and a new output directory. It checks the package files and creates and removes one simulator at a time.

```sh
scripts/check-webkit-lazy-grid --check-recorded
scripts/check-webkit-lazy-grid target/unpacked/glassloom-web target/mobile-grid
```
