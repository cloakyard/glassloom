# Supported text in SwiftUI PasteButton

All four settled runs delivered the synthetic text exactly once on the first tap. Dragging outside left that count unchanged. A later hold delivered a second copy. The final tap delivered a third.

| Device on December 29, 2026 | Light | Dark | Button size |
| --- | --- | --- | --- |
| [iPhone 17 on iOS 27.3](iPhone/interactions.json) | [Contacts](iPhone/light/contacts.txt) | [Contacts](iPhone/dark/contacts.txt) | 262 × 103 pixels |
| [iPad A16 on iPadOS 27.3](iPad/interactions.json) | [Contacts](iPad/light/contacts.txt) | [Contacts](iPad/dark/contacts.txt) | 174 × 69 pixels |

The [test page](../../../../../../../reference/catalog/Catalog.swift) accepts a single string matching `Lagoon · 03`. It displays delivery and match counts without exposing any received string. The runner seeds only the new simulator by ID using `simctl pbcopy`. Each family ran alone with Xcode 27.3 and runtime 24C64. The five screenshots per appearance record resting states. All four later crops of the Paste button matched its initial RGB pixels at the rounded accessibility bounds.

## What timing changed

- The [first iPhone experiment](attempts/immediate/) expected delivery from a hold immediately after a cancelled drag. Both appearances failed to reach two matching deliveries within the wait. The test recorded one after the drag.
- The [next experiment](attempts/one-second/) paused after the drag and assumed the count would stay at one after holding inside. That assertion failed in both appearances on both devices. Those failed assertions alone do not establish a new count.
- The [settled test](../../../../../../../reference/catalog/CatalogTests.swift) holds for 0.6 seconds, drags 182 pt down and releases outside. After a one-second pause it verifies one match. It then holds inside for 0.6 seconds and reads the count 1.5 seconds after that gesture. The final tap must add one exact match and remain stable. The [runner](../../../../../../../scripts/compare-catalog) checks the two recorded counts in order. See the [iPhone after the hold](<iPhone/light/testAcceptedPaste Held inside.png>) and [iPad after the repeat](<iPad/dark/testAcceptedPaste Repeated delivery.png>).

These runs establish a native reference for one text item. They do not isolate a minimum interval for re-contact. Permission prompts, multiple items, physical touch and equivalent Glassloom port behavior remain open. The [unsupported content test](../README.md) runs separately. Both cases describe one catalog role.

## Repeat

Run one device at a time from the repository root. See the [catalog setup](../../../../../../../reference/catalog/README.md) for dependencies.

```sh
./scripts/compare-catalog iPhone --accepted-paste --screenshots
./scripts/compare-catalog iPad --accepted-paste --screenshots
PYTHONPATH=scripts python3 -m unittest scripts.test_catalog_appearance scripts.test_audit_interactions
```
