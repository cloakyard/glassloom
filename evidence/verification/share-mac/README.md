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

## Retrying from a completion

The hidden [lifecycle probe](../../../reference/interaction/ShareBridge.m) asked for the next share synchronously inside each completion. With the [previous bridge](lifecycle-before.json) at `b6aa5fc48`, both requests failed because the closing picker still occupied the host. The [current bridge](lifecycle-after.json) releases its slot before calling the completion. A second window kept its own request open during each retry.

| Simulated event | Previous | Current |
| --- | --- | --- |
| Cancel, then select on the next request | Retry blocked | One cancellation, one selection |
| Select, then cancel the next request | Retry blocked | One selection, one cancellation |
| Duplicate callback from the preceding request | First reply delivered once | First reply delivered once, retry stays active |
| Tear down the other window's child view | One cancellation | One cancellation, retry stays active |
| Selection reporting a different picker, then cancellation by the owner | Reported selection | Ignored foreign callback and reported cancellation |

These are deliberately synchronous callbacks at the native boundary. They do not establish that a Rust application routinely reenters during completion or that AppKit sends mismatched callbacks. The picker received an inert, in-memory service object. The lifecycle run used two hidden windows, asked no installed service about availability and performed no share. The recorded results matched across two runs and an optimized build on the same Mac.

## How to repeat

On December 30, 2026, the [Objective-C probe](../../../reference/interaction/ShareBridge.m) ran on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3. A hidden AppKit window hosted the production bridge. The test recorded the arguments passed to the real picker initializer and replaced its presentation call with a check of the anchor, host and standard share menu item.

Programmatic delegate callbacks exercised cancellation, immediate retry, a stale completion from the older picker and a choice of an inert local service. Each of the eleven cases rejected a second request while busy and reported one cancellation and one handoff. A detached view was rejected. Removing a host with an outstanding picker cancelled once during teardown.

From the repository root, replay the stored evidence on any platform with Python 3.10 or later. The live commands require macOS and Xcode. Use `--lifecycle-only` to avoid querying installed service availability.

```sh
python3 scripts/verify-share-mac.py
python3 scripts/verify-share-mac.py --live --lifecycle-only
python3 scripts/verify-share-mac.py --live
```

The [Postcard review](../postcard-preview/README.md) covers preview appearance and local dismissal. Physical selection, actual destination handoff, denied access, external application focus return and spoken feedback remain unverified.
