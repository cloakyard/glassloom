# SwiftUI catalog on iPhone and iPad

Use Xcode with an iOS 27.1 or later 27.x simulator runtime, XcodeGen and Python
with Pillow. The catalog uses the SDK's `ArrangementView`. Run the commands
separately from the repository root.

```sh
./scripts/compare-catalog --check
./scripts/compare-catalog iPhone
./scripts/compare-catalog iPad
./scripts/compare-catalog iPhone --interactions
./scripts/compare-catalog iPad --interactions
```

`--check` checks the mapping against [the inventory](../../docs/swiftui-components.json)
without launching a simulator. Each live invocation creates its own simulator,
runs in light and dark appearances, then removes that simulator. Keep the printed
`target/catalog-*` directory with its original sources and results.

**Page captures** record a foreground SwiftUI window and check its appearance,
dimensions and nonblank content. Review both contact sheets and inspect the
full-size PNGs before judging visibility. Adaptive layouts can collapse columns,
hide items or move actions into menus. In `results.json`, a `page` entry identifies
the containing scene, `configured` marks functionality present but inactive, and
`excluded` gives the platform or scene limitation. Read these alongside the
individual captures and failures. To retry one page, append `--page documents`,
for example. The [document browser](https://developer.apple.com/documentation/swiftui/documentlaunchview)
declares plain-text support. The title can fade in before the browser. The runner
checks that both regions have content and retains early frames in separate PNGs.
The test never opens or creates a document.

**Interaction runs** use XCTest contacts and typing. Compare the individual case
results in `interactions.json` with each appearance's log and XCResult bundle.
Use `--interactions --test testGlassButton` for an isolated retry. A double tap
checks the action count. It leaves the spring phase at the next press unknown.
The editing test reads character counts and never reads the clipboard.
The values test taps the switch track inside its labeled form row, then checks
the accessible value and bound state independently.

These native references leave Glassloom comparisons, physical display timing,
keyboard traversal and assistive technology open. Use [the touch studies](../../scripts/compare-touch)
for recorded trajectories and [the spring checks](../../scripts/check-springs)
for sampled position and velocity.
