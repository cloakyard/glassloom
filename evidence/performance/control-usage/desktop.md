# Desktop control usage in Glassloom

The 134 catalog rows with a Rust mapping use **106 types in 47 top-level implementation modules**. One type can support several roles, and a role can involve several types.

In 14 installable starters and 11 illustrative app examples, **34 rows recur, 60 appear once and 40 have no match**. All 40 appear in the other 39 examples. Of those 40 roles, 17 have just one example each.

This inventory counts source references in this repository. Several starters focus on one control. Counts overlap across roles and can include diagnostic code. For instance, Atlas and Quill both use the [same report](../../../crates/glassloom/examples/quill/report.rs) to read text alignment. Estimates of external demand and runtime cost require separate evidence.

## Where reuse shows up

Each cell counts distinct consumers with at least one match. The last column excludes the defining module of each matched symbol.

| Catalog role | Starters | Apps | Other examples | Integration tests | Other Rust modules |
|---|---:|---:|---:|---:|---:|
| Button | 9 | 10 | 14 | 3 | 11 |
| Toggle | 6 | 5 | 10 | 1 | 1 |
| Window | 2 | 8 | 2 | 1 | 2 |
| glassEffect | 7 | 2 | 14 | 3 | 18 |
| Material | 1 | 0 | 3 | 1 | 4 |
| Slider | 6 | 3 | 5 | 3 | 1 |
| Picker | 6 | 1 | 3 | 1 | 0 |
| TextField | 4 | 3 | 7 | 2 | 2 |
| Table | 0 | 0 | 2 | 1 | 0 |
| SharePreview | 0 | 1 | 0 | 2 | 0 |
| ContainerRelativeShape | 0 | 0 | 1 | 1 | 0 |
| ConcentricRectangle | 0 | 0 | 1 | 0 | 0 |

### How the examples share code

- [Notebook](../../../crates/glassloom/examples/notebook/scene.rs) builds its View menu with `GlassCommandMenu::view()`. The audit follows that [factory](../../../crates/glassloom/src/commands.rs) to the shared sidebar group and the inspector and toolbar actions in the menu. Notebook handles all three toggles and toolbar customization. The three rows share one app workflow.
- [Paths](../../../crates/glassloom/examples/paths/scene.rs) calls `GlassContainerShape::relative` with a fill color and compares it with an explicitly drawn concentric shape. The inventory counts that relative shape once. GPUI's `div().relative()` changes layout and takes no color.
- [Shapes](../../../crates/glassloom/examples/shapes/inherited.rs) wraps changing layouts in [GlassCornerScope](../../../crates/glassloom/src/corner_scope.rs). The nearest scope supplies the parent bounds and radius for nested contours. This is the catalog match for ConcentricRectangle.
- The [Linux and Windows motion example](../../../crates/glassloom/examples/material_motion.rs) uses the [same material scene](../../../crates/glassloom/examples/material/motion.rs) as the Metal comparison. The inventory counts the desktop example once, regardless of how many platforms run it.

## Suggested scope

- Protect shared glass, button, toggle, slider, picker and text input behavior first. Keep host window integration available to app authors. Surface and button changes deserve regression checks in dependent controls.
- Present related roles together. ToolbarItem and toolbar share GlassToolbar and the same six app or starter matches. Group the six GlassShape variants as options, and describe lazy rows and grids under GlassScrollView. Avoid counting each as an independent implementation.
- Keep command groups in the Notebook workflow. Use the existing Shapes, Gradients and Splits examples for inherited corners, radial and angular gradients, and horizontal and vertical split views. Keep table and editor workflows discoverable as recipes. App-specific actions are composed in the host. The audit pairs clipboard availability with the clipboard type, document creation with the NewDraft action and device capture with the Lightbox command group.

## Reproduce and inspect

Run `python3 scripts/audit-control-usage.py` at the repository root. After reviewing source changes, pass `--write` to regenerate [desktop.json](desktop.json), then update this summary. The JSON lists every consumer, mapping, signal and match. Run `python3 -m unittest discover -s scripts -p test_audit_control_usage.py` to check the table against current sources and test the scanner.

- The starter file lists come from [scripts/install](../../../scripts/install). The 11 illustrative apps are almanac, atlas, daybreak, dispatch, folio, notebook, palette, postcard, quill, studio and waypoints. For these apps and the 39 other examples, the scanner follows explicit `#[path]` modules and `include!` calls from each entry point within `crates/glassloom/examples`. A shared file counts for each example that uses it.
- The 11 top-level Rust integration test files under `crates/glassloom/tests` include API fixtures and [share item checks](../../../crates/glassloom/tests/share_items.rs). Module references cover 70 top-level groups under `crates/glassloom/src`, grouping sibling files and directories. The scanner skips `tests.rs`, test directories and conventional top-level test modules. It omits other crates, external consumers and runtime verification.
- The lexical scan drops comments, literals and imports and handles simple type aliases in imports. It counts 104 rows by symbol and 30 by proxy. Button requires `GlassButton::new` to avoid keyboard helpers. Proxies include the View menu factory and method calls paired with an owner type anywhere in one consumer. Outline and disclosure share an array-based children pattern. Lazy grid uses lanes and lazy stack uses items, so a consumer may match both. Shared types, inferred receivers, unqualified variants, implicit module paths, macros, conditional code and files outside the sampled directories can cause overcounts or omissions.
- SettingsLink uses the [Library starter](../../../crates/glassloom/examples/library/scene.rs) as its example. The audit looks for a `GlassButton::new` callback that calls `.show_settings()` and requires a `GlassSettingsWindow` in the same consumer. The [settings presenter](../../../crates/glassloom/examples/library/settings.rs) can live in a separate file. An unrelated settings shortcut or an ordinary button alone cannot match. This conservative proxy can miss handlers with other names, indirect callbacks and computed labels.

Source inspection on macOS 27.3.1 (26C91). No visual or input comparison was performed.
