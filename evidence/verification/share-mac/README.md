# Preserve the reviewed item in the Mac share picker

**Partial.** The AppKit picker received the exact UTF-8 value for **11 of 11** reviewed items, up from [eight](before.json). The [Mac bridge](../../../crates/glassloom/src/share/mac.m) keeps a typed URL whenever Foundation returns the identical address. If Foundation changes the query, Glassloom supplies the original text to the picker. The user's approved value stays intact.

| Reviewed query | Previous picker query | Revised item type |
| --- | --- | --- |
| `tag[]=a&tag[]=b` | `tag%5B%5D=a&tag%5B%5D=b` | Text |
| `filter=a\|b` | `filter=a%7Cb` | Text |
| `literal=%` | `literal=%25` | Text |
| `encoded=%5B1%5D` | Unchanged | URL |

The [replay](after.json) includes the seven accepted strings from the [shared Rust and Web fixtures](../../../crates/glassloom/tests/share-items.json) plus four queries supplied directly to the native boundary. All five ordinary or already escaped links retained URL types. The text samples include a multiline selection with whitespace and Unicode.

## Destination availability

For each payload the probe asked four AppKit services whether they could accept the item. Mail and Messages accepted all eleven. AirDrop and Reading List accepted the five typed links. The latter two ceased to be options for the three URLs now supplied as literal text. Other machines may offer different services.

This measures eligibility only. No service performed a share. No recipient, clipboard, permissions prompt or visible share sheet was involved.

## How to repeat

On December 30, 2026, the [Objective-C probe](../../../reference/interaction/ShareBridge.m) ran on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3. A hidden AppKit window hosted the production bridge. The test recorded the arguments passed to the real picker initializer and replaced its presentation call with a check of the anchor, host and standard share menu item.

Programmatic delegate callbacks exercised cancellation, immediate retry, a stale completion from the older picker and a choice of an inert local service. Each of the eleven cases rejected a second request while busy and reported one cancellation and one handoff. A detached view was rejected. Removing a host with an outstanding picker cancelled once during teardown.

From the repository root, replay the stored evidence on any platform with Python 3.10 or later. The second command requires macOS and Xcode.

```sh
python3 scripts/verify-share-mac.py
python3 scripts/verify-share-mac.py --live
```

The [Postcard review](../postcard-preview/README.md) covers preview appearance and local dismissal. Physical selection, actual destination handoff, denied access, external application focus return and spoken feedback remain unverified.
