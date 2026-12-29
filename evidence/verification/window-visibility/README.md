# Window visibility after the first presentation

The [earlier SwiftUI replay](../../interaction/apple-27/catalog/windows/README.md) found disabled commands throughout. In the [new fixture](WindowVisibility.swift), the buttons present at launch still read **Show Window** and stay disabled. A second pair inserted after Writing Desk and Desk Tools have each opened once report their target names and stay enabled. Both pairs occupy the same Catalog window. The working buttons remain mounted through closure and reopening. This establishes a working configuration on this Mac. The reason for the initial disabled state remains unknown.

## Native observations

On December 30, 2026, [light](light.json) and [dark](dark.json) ran on macOS 27.3.1 (26C91) at 2× with Xcode 27.3 (27C47), standard contrast, motion and transparency. The two files differ only in appearance. The fixture uses SwiftUI `openWindow` once per target before inserting the active controls. No subsequent presentation calls that API.

The in-process Accessibility client invokes AXPress on each SwiftUI button. A binding adds two SwiftUI WindowVisibilityToggle commands to the Panels menu. The fixture opens the menu on the current key window, cancels menu tracking after 120 ms, reads the updated command labels and enabled states, and dispatches selected items through NSMenu. Minimize and Close use AppKit title-bar button clicks. Each sample allows 550 ms for the preceding action to settle.

| Action | Observation in both appearances |
| --- | --- |
| Hide and show Desk Tools with both controls | Both labels change together between Show Desk Tools and Hide Desk Tools. Writing Desk keeps keyboard focus. |
| Hide and show Writing Desk with both controls | Catalog becomes key on hide. Writing Desk becomes key on show. |
| Minimize Writing Desk | Both commands read Show Writing Desk while the window is minimized. |
| Choose Show Writing Desk in Panels | The same NSWindow object returns, becomes key and both commands read Hide Writing Desk. |
| Close both targets with their title-bar buttons | Each target’s commands switch to Show. The tools button and desk menu command reopen their respective windows. |

## Paired Web results

The [browser replay](../../../site/scripts/test-window-visibility.mjs) compares [90 Web states](web.jsonl) to the 30 native states above. Each of Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran the same 15 actions in each appearance at 1180 × 900 CSS pixels and 2× on the same host. The module was `glassloom-47a24928d647e41d` from the extracted preview `Glassloom-Web-dev-4b61b3d0e37e.zip`.

The [desktop replay](../document-scenes/README.md) checks the editor button on macOS, Windows 11 ARM and Ubuntu ARM with X11. A minimized window stays open. Its button switches to Show and restores the same window, then switches back to Hide. A native close also switches the button to Show, this time to create a window. These checks cover the button. Desktop menu presentation and Wayland minimization remain outside the comparison.

The Web fixture uses a mounted glass button and a menu item bound to each scene. It calls DOM click on the command to preserve the editor’s focus during activation. All 90 states matched for visibility, both labels and the scene owning keyboard focus. Both bindings remained enabled, and expanded state followed actual visibility. The same editor instance survived minimization in every run. Each target array records its observed state, button label and menu label, in that order.

Web lets developers bind controls before first opening the window. It does not reproduce the disabled launch buttons. These comparisons cover in-page scenes. The browser reserves OS minimization for its users. The [separate scene replay](../window-scenes/README.md) covers detached close and early bindings. The new evidence resolves that report’s open comparison for enabled commands. Physical input, actual menu-bar pointer navigation, VoiceOver speech, timing, window chrome and behavior on other OS builds remain unverified.

## Repeat

Grade the archived recordings from the repository root. Seven altered copies failed grading when they changed native command availability, a native title, either restoration identity, Web focus, a Web menu title or the presence of an appearance.

```sh
node site/scripts/test-window-visibility.mjs
```

For a fresh browser run, install the [Playwright dependencies](../../../docs/agent-inspection.md#first-replay) and point the command at an extracted Web package.

```sh
node site/scripts/test-window-visibility.mjs "$PACKAGE_DIR"
```

For a fresh native run, keep the fixture in front on a logged-in Mac. Its appearance setting affects this process alone. Commands use the English system labels recorded above.

```sh
set -e
ref=evidence/verification/window-visibility
mkdir -p target
out=$(mktemp -d "$PWD/target/visibility.XXXXXX")
xcrun swiftc -warnings-as-errors -parse-as-library "$ref/WindowVisibility.swift" -o "$out/WindowVisibility"
for theme in light dark; do
  STUDY_THEME="$theme" "$out/WindowVisibility" > "$out/$theme.json"
  diff -u "$ref/$theme.json" "$out/$theme.json"
done
```
