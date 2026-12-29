# File transfers, rename and edit in the Web launcher

[Browser comparison](after.jsonl) · [Before the fixes](before.jsonl) · [Folio on the site](../../web/folio.json) · [How to mount the launcher](../../../ports/web/README.md#launch-a-document-library)

The [launcher](../../../ports/web/launch-view.mjs) now creates controls and a device picker for each dialog. Cancel returns focus to the requester. A late picker result, a previously held Save button and a second file at a reused path cannot approve an operation the user did not review. Import keeps the exact bytes it decoded, so a subsequent download works even if the original provider becomes unavailable.

## Scope and results

On December 29, 2026 the [replay](../../../site/scripts/test-file-transfers.mjs) loaded the public entry and stylesheet from the versioned Web build on macOS 27.3.1 (26C91), ARM64. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 each ran light and dark at 402 × 874 CSS px with scale 3 and 820 × 1180 with scale 2. Playwright used simulated taps, keyboard input, file chooser interception and browser downloads. These are twelve browser configurations.

The SwiftUI references used XCTest on [iPhone 17](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) simulators running version 27.3 (24C64). The replay reads their dimensions, appearance, scale and [recorded command results](../../../reference/catalog/CatalogTests.swift). Both references used standard motion, transparency and contrast. The comparison concerns the following outcomes.

| Action | SwiftUI reference | Web result in all 12 configurations |
| --- | --- | --- |
| Import | Open the picker and cancel | Dismiss the import dialog without adding a file or changing the selected document. Return focus to Import. |
| Export | Cancel choosing a destination | Cancel the copy without creating or replacing a file. Return focus to Export. |
| Move | Cancel moving a temporary marker containing “Lagoon” | Cancel the move, then download the original six bytes from Shelf. |
| Rename | Activate the rename action | Select just the name before the extension. Escape returns to Rename. A valid Return keeps the extension. |
| Edit | Enter editing and return to viewing | Edit becomes Done. Forget removes one recent entry. Done restores the controls and the removed entry still downloads from Files. |

The SwiftUI reference covers cancellation and command activation. The remaining checks exercise the Web library's own guarantees. The app keeps files in a session. A successful **Export** makes a copy on Shelf. **Move** transfers the saved copy to Archive. **Download** asks the browser to save the bytes. None of these actions modifies a file on the user's disk in place.

## Failure recovery and input

| Probe | Earlier build | Revised build |
| --- | ---: | ---: |
| Reject a stale picker, old confirmation and replaced move source | 0/36 | 36/36 |
| Honor a vetoed opener, inert host and held Return | 0/36 | 36/36 |
| Mark a read busy, respond to native dialog closure and return from abort before its provider | 0/36 | 36/36 |
| Reject duplicates before I/O, retain reviewed bytes and forget by normalized path | 0/36 | 36/36 |
| Handle dismissal, teardown, cancelled batches, concurrent conflicts and provider failure | 60/60 | 60/60 |

The delayed reads, provider failures and retained control events use controlled inputs. Aborting [importFiles](../../../ports/web/documents.mjs) rejects the pending request immediately. The browser's underlying read can still finish. A second destination check at commit prevents two concurrent imports from claiming the same normalized name.

- Each configuration rejected four mixed selections as a unit. Unsupported extension, invalid UTF-8, 65,537 bytes and a case-insensitive duplicate all left files, recents and the selected document unchanged.
- All 96 successful downloads had the expected names and bytes. The fixtures included a 65,536-byte file, a UTF-8 signature, CRLF, an emoji and markup rendered as inert text. A move and an export into occupied destinations preserved the two different original payloads.
- The shared [presentation](../../../ports/web/presentation.mjs) keeps Tab and Shift-Tab inside the modal. The replay observed one opening effect under standard motion and none under reduced motion. The disclosure for Files in this session grew from 20 to at least 44 CSS px at standard size. All measured launcher, file list and export controls met 44 × 44 CSS px at 100% in left-to-right layout and at 200% in right-to-left layout. No horizontal clipping appeared in those 24 checks.
- The separate [site replay](../../../site/scripts/test-folio.mjs) checked the 40-step desktop inventory sequence in each appearance and browser. The Chromium light run exercised WebGPU with SwiftShader launch flags. The remaining five used the opaque fallback.

The browser tests did not drive the operating system's file provider UI. Native overwrite prompts, persistent grants, moving across volumes or providers, physical touch, speech, pixel fidelity and elapsed animation timing remain unverified here.

## Repeat

Use the repository's Node environment with the site's Playwright engines installed. Supply a new build directory, or pass an extracted `glassloom-web` folder to the second command.

```sh
node ports/web/build.mjs target/files-preview
node site/scripts/test-file-transfers.mjs target/files-preview
```

The earlier report uses the build from commit `2705ef436` with `--baseline`. That mode records the failure probes and layout observations without requiring the fixes or running the full transfer sequence. The revised report requires every check to pass.
