# Switching command menus during focus restoration

Switching from Edit to View closes Edit and restores focus to its editor. If the editor's focus handler disabled View, the old [controller](../../../../ports/web/commands.mjs) still opened it. Down and Enter then ran a command against the newly selected document. A hidden or detached View opener could also accept a keyboard switch before dismissal began.

The controller now checks the destination before closing Edit and again after focus returns. An unavailable destination leaves Edit usable if dismissal has not started. If the destination becomes unavailable during dismissal, both menus stay closed and the editor retains focus. A valid switch picks up the current document.

## Results

The [replay](../../../../site/scripts/test-menu-switch.mjs) compared the extracted Web package `glassloom-83934282eb4d381e` at `4f8bcfbf9` with the local build `glassloom-e01756594a9221e3`. Only `commands.mjs` differed in the two module directories.

| Expected outcome | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Keep Edit open if View is already disabled, ARIA-disabled, inert or inactive | 24/24 | 24/24 |
| Keep Edit open if View is already hidden, removed or moved outside the bar | 0/30 | 30/30 |
| Cancel the switch if restoration disables View, makes it inert or makes the menu inactive | 0/48 | 48/48 |
| Cancel the switch if restoration hides, removes or moves View outside the bar | 0/60 | 60/60 |
| Bind View to River when focus restoration changes the document from Lake | 12/12 | 12/12 |
| Total | 36/174 | 174/174 |

The December 29, 2026 run used Playwright headlessly on macOS 27.3.1 (26C91) with Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each browser ran a left-to-right document and a right-to-left closed shadow root at 430 × 844 CSS px and 2×. Cases covered native and ARIA disablement, an inert parent, the hidden attribute, an ancestor with display none or hidden visibility, removal, relocation and the menu's active predicate.

Keyboard runs opened Edit with Down and switched with Right or Left according to direction. They used light appearance with ordinary motion. Dark appearance with Reduce Motion used browser touch taps on both openers. Only the keyboard runs addressed already unavailable targets. Every run then sent Down and Enter to check which action could actually execute. The traces record the open menu, expanded buttons, focus, whether the editor received focus during the switch, final dismissal with editor focus and the action target.

Physical touch, assistive technology speech, animation timing and SwiftUI visual comparisons remain unverified by this replay.

## Reproduce

With site dependencies and Playwright installed, run from the repository root. An extracted ZIP directory works in place of the build output.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/package"
node site/scripts/test-menu-switch.mjs "$out/package" > "$out/result.jsonl"
```

The test writes the observations before asserting. The previous package exits with 138 failed cases.
