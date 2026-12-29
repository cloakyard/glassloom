# Place Library menu focus in Web components

Embedding the [Place Library](../../../ports/web/library.mjs) in a shadow root broke two actions. Down Arrow stayed on **Mark for review…**, so Return opened the wrong dialog. A tap on the review command dismissed the menu before the action ran. The document reported the shadow host as both the focused element and the pointer target.

The library now reads focus inside the menu’s own tree. It shares [outside click and focus handling](../../../ports/web/menu-motion.mjs) with the command bar. Each enclosing tree checks whether input has left its host. The inner tree distinguishes a command from a dismissal.

| Expected result | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Down Arrow and Return reach the removal confirmation in a shadow root | 0/18 | 18/18 |
| Tapping the review item opens its alert in a shadow root | 0/18 | 18/18 |
| Both actions work in the regular document | 6/6 | 6/6 |

The [library replay](../../../site/scripts/test-library-shadow.mjs) ran on macOS 27.3.1 (26C91) with Playwright keyboard and emulated touch input at 820 × 1180 CSS px. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 each ran normal and reduced motion in four hosts. The hosts used light DOM, open and closed shadow roots, and an open root inside a closed root mounted before attachment. We compared Web module `glassloom-97ff7e53f88a270e` with `glassloom-08945b6ecbdc42c4`. Two runs of the revised module produced identical logs.

Shift-F10 opens the selected row’s menu. Escape cancels removal, returning focus to the list with Pine selected. Opening Place actions and tapping **Mark for review…** presents a review alert. Return commits one review and zero removals. Separate checks dismiss the menu by moving focus within the component, tapping outside it and focusing a sibling in the enclosing shadow root.

In eight Chromium cases, the browser accessibility tree exposed the named Pine menu and focused **Remove place…** item. The removal dialog focused its heading. The review alert focused **Mark reviewed**. Both prompts exposed their names and descriptions. After review the tree reported focus on the Places listbox with Pine selected. Firefox and WebKit checks use DOM focus, roles and labels. The [command menu replay](../../../site/scripts/test-menu-shadow.mjs) also passed [48 cases](commands.jsonl) at 402 and 820 CSS px.

These are headless tests with a small host using the shipped controllers. Screen reader speech, assistive gestures, physical input and simultaneous SwiftUI comparisons remain unverified.

## Repeat

Point `PACKAGE_DIR` at the extracted Web archive directory containing the versioned module. From the repository root with the site’s Playwright dependencies installed, run

```sh
node site/scripts/test-library-shadow.mjs "$PACKAGE_DIR"
GLASSLOOM_WEB_PACKAGE="$PACKAGE_DIR" node site/scripts/test-menu-shadow.mjs
```

Append `--baseline` to the library command to record earlier behavior without enforcing the new assertions.
