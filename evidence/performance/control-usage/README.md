# Which controls should Glassloom keep?

Start with surfaces, buttons, switches, sliders and pickers. They recur across the shipped examples and share gesture handling, glass layers and motion. Navigation, search, text input and lists belong in the same interaction checks. Use a focused example for each specialized workflow, such as editing a large table.

## What changed in 0.3

The [developer catalog](../../../docs/controls.md) lists 104 entries. The [verification record](../../../docs/components.md) also follows 15 variants, five actions and ten deferred roles across four platforms. The [scope file](../../../docs/control-catalog.json) assigns every role once. Use `python3 scripts/progress.py --control PasteButton` to find its parent and outstanding comparisons.

- Removed standalone Paste and New Document factories. Folio and Studio use standard buttons. Folio reads the clipboard at activation and avoids copying text to decide whether the button is enabled. Studio dispatches the same New Draft action as the keyboard shortcut.
- Removed the inspector and toolbar group factories. The View menu retains the existing shortcuts. The shared command definitions are reused across triggers.
- Removed fixed device actions from both libraries. Lightbox supplies its own commands. The provider is checked again before activation.
- Removed three obsolete reference listings from the catalog. Navigation uses stacks and split views. Menus use Menu and the contextMenu modifier. The three old names never had separate implementations or counted toward the 134 verification targets.
- Moved the sound and notification form to the [Preferences example](../../../site/src/preferences.mjs). Its keyboard shortcuts and field names belong to that form. Applications can compose a picker, switch and slider with their own form model.
- Removed both Library controllers from the default Web import. The standalone package still supplies them as opt-in [list](../../../ports/web/library.mjs) and [settings](../../../ports/web/library-settings.mjs) modules.
- Replaced custom toggle and choice handling in [Glass in motion](../../../site/src/pages/showcase/interaction.astro), [Shapes](../../../site/src/pages/showcase/shapes.astro) and [Postcard](../../../site/src/pages/showcase/postcard.astro) with the shared switch and picker. Postcard draws the picker on the same live surface.

## What the inventory measures

The [desktop inventory](desktop.md) traces starter projects and illustrative apps separately from studies, integration tests and internal references. Its 134 catalog rows map to 105 Rust types in 46 modules. The narrower sample misses 40 roles that appear elsewhere in examples. Notebook's View menu assembles the sidebar, inspector and toolbar command groups. Paths exercises relative and concentric geometry. Those roles share two types.

The [Web inventory](web.json) counts direct named imports in application files. Of 89 exports, 24 occur in multiple files, 57 in one and eight have no direct match. The most frequent are mountSurface (29), mountTouchSlider (20) and shapeLayer (19). Static imports can be unused. A single import can serve many pages. React wrappers, dynamic calls, local re-exports and use inside Glassloom can hide dependencies. Neither inventory measures external app usage.

| Web exports absent from direct app imports | Reason to keep |
| --- | --- |
| arrangementFrames, editorDefaults | Pane layout and editor, slider and refresh policies use these internally. |
| createGlassRenderer, lensParameters | Low-level rendering and material packing underlie the surface and GPU checks. |
| mountLazyCollection | Tables and virtual pickers use the same scrolling engine. |
| loadIntrinsicGrid, mountDisclosure, mountStepper | Content-sized forms, expandable sections and numeric input have independent interaction checks and integration instructions. |

The [independent app review](independent-apps.md) found direct matches for 94 of 134 roles across four public SwiftUI projects. In particular, 32 of the 40 roles absent from the starter and app sample appeared in independent code.

## Cost of the Web entry

On December 29, 2026 we traced the files loaded during a clean ES module import on Node 26.15.1. The first two builds differ only in packaging of the three app controllers. The third moves fixed capture commands into the app. The fourth build checks a command against the same target it invokes. The last row uses [direct imports](../../../ports/web/README.md#load-only-the-controls-a-page-uses) from the same trimmed build.

| Import | Eager modules | Raw JavaScript bytes |
| --- | ---: | ---: |
| Full entry before removal, glassloom-b37bfd0c5483216a | 60 | 912,836 |
| Full entry after removal, glassloom-071387ad40bd2ea2 | 57 | 889,216 |
| After device preset removal, glassloom-827f5224ebe13c85 | 57 | 888,773 |
| After command validation, glassloom-be5c6eb2d8b7393d | 57 | 889,145 |
| Surface, shader loader, button, slider, switch and picker | 19 | 383,129 |

The default entry now loads 23,691 fewer bytes of JavaScript. Direct imports avoid another 506,016 bytes for the illustrated form. These measurements exclude compression, CSS, shaders, lazy loading, bundler optimizations and runtime timing.

## Checks after removing the presets

On December 29, 2026 the development package passed the following checks on an Apple silicon Mac with macOS 27.3.1 (26C91), Xcode 27.3, Rust 1.101.0 and Node 26.15.1.

### Rust and desktop

- All 593 library and integration tests and five documentation examples passed. A fresh install verified all 13 archive checksums, built 14 starters, passed 51 consumer tests and exercised slider increment and decrement through accessibility.
- The compiler rejected each of the five removed factories and three capture actions by name. Among 158 Rust source files in the archive, only the Lightbox starter defined the capture actions. [Installed API checks](../../../scripts/check-registry) require the shared replacements. Regression tests inject each retired API into mock documentation and require rejection.
- Two [Mac replays](mac-actions.json) produced identical reports for 238 frames each. The final probe used revision `a639ad3f2`, a 2× display, scripted pointer and keyboard input, and native menu commands. Studio covered 37 states, Lightbox 39, Folio 40 and Notebook 61 in each appearance. The grader converts embedded color profiles to sRGB and checks the actual backing scale and foreground window before measuring controls.
- The shared graders also reproduced all 1,352 archived desktop frames across macOS, Windows and Linux. Windows ARM64 passed `cargo check` for the library, tests and examples with and without `windows-glass`. The Windows and Linux runtime evidence comes from earlier recordings.

### Web

The [Web consumer](../../web/consumer.json) passed from source and from the extracted ZIP in Chromium 161, Firefox 162 and WebKit 27.2. Two builds produced the same 480,802-byte ZIP with SHA-256 `a604e7690ef3a731064bbbf235c71cd28df81487711fd0fb70ac8611e46b1e40`. All 85 manifest checks passed. Separate imports tested the default entry and both optional Library controllers. A test that restored only the direct device preset in a temporary module failed as expected.

All 3,848 interaction replays passed. Against the previous package, 3,836 records matched after accounting for the module name. Four swipe traces differed by at most 0.11 CSS pixels at an edge. Eight unmounted picker records differed in focus timing. With separate checks for immediate cleanup and [focus after paint](../../verification/lazy-picker-handoff/README.md#focus-after-teardown), three runs of all 648 picker cases then matched byte for byte. The original Firefox Library fixture occasionally missed an Escape keydown. Its cause remains open.

### Command dispatch

A closed menu used to look up the target again after checking availability. The target could change between those calls. The shared dispatcher now checks and invokes the same object. [Repeated commands](web-actions.jsonl) produced identical counts per engine across the three browsers. The test uses programmatic toolbar invocation and synthetic shortcuts. It counts callbacks and does not measure latency.

| Input | Context reads before | Context reads now | Availability checks before | Availability checks now | Actions executed per run |
| --- | ---: | ---: | ---: | ---: | ---: |
| Toolbar | 2,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| Keyboard shortcut | 3,000 | 1,000 | 2,000 | 1,000 | 1,000 |

### Catalog

The default directory went from 170,525 to 81,198 bytes of uncompressed HTML by moving comparison details to a separate page. The two pages together contain more data. All three engines checked the 104 entries, both directions of the Paste link, the full set of API names, and every platform evidence link.

## Repeat

Run from the repository root with the site dependencies installed.

```sh
python3 scripts/audit-control-usage.py
node site/scripts/audit-control-usage.mjs
```

To compare command callbacks, pass the two extracted module directories to [the measurement script](../../../site/scripts/measure-command-dispatch.mjs).

```sh
node site/scripts/measure-command-dispatch.mjs "$PREVIOUS_MODULE_DIR" "$CURRENT_MODULE_DIR"
```

Inspect the listed files before changing scope. Pass `--write` to refresh either inventory after review. The release workflow also checks the actual extracted entry for app-specific exports and eager imports.
