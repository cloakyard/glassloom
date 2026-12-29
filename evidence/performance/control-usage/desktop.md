# Desktop control usage in Glassloom

The 134 catalog rows with a Rust mapping name **104 types in 46 top-level implementation modules**. These numbers describe different things. One type can support several roles, and a role can involve several types.

In 14 installable starters and 11 illustrative app examples, **31 rows recur, 59 appear once and 43 have no direct match**. One additional row needs manual inspection. Of those 43 without a match, 38 appear in other examples. SidebarCommands, InspectorCommands, ToolbarCommands, ConcentricRectangle and ContainerRelativeShape have integration test references alone among the examples and tests sampled.

This is a source inventory of this repository. It measures neither external demand nor runtime cost. The chosen examples deliberately demonstrate features, and several starters focus on one control. Counts overlap across roles.

## Where reuse shows up

Each cell counts distinct consumers with at least one match. The last column excludes the defining module of each matched symbol.

| Catalog role | Starters | Apps | Other examples | Integration tests | Other Rust modules |
|---|---:|---:|---:|---:|---:|
| Button | 9 | 10 | 10 | 2 | 12 |
| Toggle | 6 | 5 | 10 | 1 | 1 |
| Window | 2 | 8 | 1 | 1 | 2 |
| glassEffect | 7 | 2 | 14 | 3 | 18 |
| Slider | 6 | 3 | 5 | 3 | 1 |
| Picker | 6 | 1 | 3 | 1 | 0 |
| TextField | 3 | 3 | 6 | 2 | 2 |
| Table | 0 | 0 | 2 | 1 | 0 |

## Suggested scope

- Protect shared glass, button, toggle, slider, picker and text input behavior first. Keep host window integration available to app authors. Surface and button changes deserve regression checks in dependent controls.
- Present related roles together. ToolbarItem and toolbar share GlassToolbar and the same six app or starter matches. Group the six GlassShape variants as options, and describe lazy rows and grids under GlassScrollView. Avoid counting each as an independent implementation.
- Review specialist command groups and container geometry before expanding their examples. Keep table and editor workflows discoverable as focused recipes. The table studies demonstrate why a lack of starter matches alone is insufficient grounds to remove a control. This inventory changes no API or priority.

## Reproduce and inspect

Run `python3 scripts/audit-control-usage.py` at the repository root. After reviewing source changes, pass `--write` to regenerate [desktop.json](desktop.json) and update the summary here. The JSON lists every consumer, mapping, signal and match. The script checks the JSON only.

- The starter file lists come from [scripts/install](../../../scripts/install). The curated app examples are almanac, atlas, daybreak, dispatch, folio, notebook, palette, postcard, quill, studio and waypoints. Each nonstarter includes its entry point and same-name directory. The other 37 examples include dedicated studies, probes and small workflows.
- Tests cover 10 top-level Rust integration test files under `crates/glassloom/tests`, including API fixtures. Module references cover 69 top-level groups under `crates/glassloom/src`, grouping sibling files and directories. The scanner skips tests.rs, tests directories and conventional top-level test modules. It omits other crates, external consumers and runtime verification.
- The lexical scan drops comments, literals and imports and handles simple type aliases in imports. It counts 109 rows by symbol and 24 by proxy. Button requires `GlassButton::new` to avoid keyboard helpers. Proxy matches can combine a method and type anywhere in one consumer. Outline and disclosure share an array-based children pattern. Lazy grid uses lanes and lazy stack uses items, so a consumer may match both. Shared types, inferred receivers, unqualified variants, macros, conditional code and shared files outside the sampled directories can cause overcounts or omissions.
- SettingsLink has no unique signal. Its JSON matches are null. The [library scene](../../../crates/glassloom/examples/library/scene.rs) explicitly wires its “Open Settings” button to the settings window. A general match on any button would overstate reuse.

Source inspection on macOS 27.3.1 (26C91). No visual or input comparison was performed.
