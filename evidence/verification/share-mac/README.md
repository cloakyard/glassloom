# ShareLink on macOS

**Verified for the Postcard text and URL paths.** The [SwiftUI reference](../../../reference/interaction/ShareReference.swift) and the [Glassloom example](../../../crates/glassloom/examples/postcard/scene.rs) open the AppKit picker directly below the Share button. The [original comparison](placement-before.json) found the popover 260 pt left and 189 pt below its SwiftUI position. The bridge now reads the last painted, clipped bounds of the opener in the same window when the review closes. A programmatic request with no available opener retains the window-center fallback.

## Picker placement and recovery

On December 30, 2026, two runs produced identical reports on an Apple M2 Max with macOS 27.3.1 (26C91), Xcode 27.3 and Rust 1.101.0. The [2× display](conditions.json) was in dark appearance with standard contrast, transparency and motion. The [driver](../../../reference/interaction/SharePicker.swift) used AXPress and scripted keyboard events in foreground windows with 640 × 480 pt content. Each picker opened twice per run across text and URL. Horizontal offset measures the popover center relative to the button center. Vertical gap measures its top edge relative to the button’s lower edge.

| Run | Button | Panel width | Horizontal offset | Vertical gap |
| --- | --- | --- | --- | --- |
| [SwiftUI](native.json) | 63 × 28 pt | 266 pt | −0.5 pt | 0 pt |
| [Original Postcard](placement-before.json) | 63 × 28 pt | 266 pt | −260.5 pt | 189 pt |
| [Updated Postcard](system.json) | 63 × 28 pt | 266 pt | −0.5 pt | 0 pt |

The driver sampled the accessible panel 13 times per opening, starting when the popover became available and waiting 1/24 s between queries. Neither horizontal center nor top edge moved in the SwiftUI and updated Glassloom runs. These are accessibility bounds. The compositor can animate visible pixels independently. The hidden bridge tests also cover flipped coordinates, offset origins, clipped and offscreen openers, missing bounds, empty bounds and nonfinite values.

The unmodified Postcard opened the installed chooser for both items and dismissed it with Escape. A second copy linked a [local service](../../../reference/interaction/ShareLocal.m) through the AppKit delegate. It offered one named test destination that launched a separate temporary draft app through NSWorkspace. The driver only selected that exact test button, never a suggested contact or account.

| [Local action](picker.json) | Cases | Result |
| --- | ---: | --- |
| Escape | 2 | Cancelled once each, no receiver receipt |
| Discard in the draft app | 2 | HandedOff once each, correct incoming value, empty saved value |
| Keep in the draft app | 3 | HandedOff once each, exact saved text or URL including query and fragment |

All nine Postcard interactions per run disabled and unfocused Share during the picker, then returned focus to the enabled opener in the active Postcard window. Space reopened the review without a focus adjustment. A handoff records selection, even when the receiver later discards the item. No message was sent and the driver did not use the clipboard or save a list of installed services.

The [desktop comparison](../postcard-preview/README.md) covers light and dark preview appearance, pointer and keyboard input, and local dismissal. The [clipboard replay](../../interaction/postcard/README.md) records local actions and outcomes. Real accounts, permission prompts, spoken VoiceOver feedback, physical input and displayed animation timing remain outside this check.

## Preserve the reviewed item

The AppKit picker received the exact UTF-8 value for **11 of 11** reviewed items, up from [eight](before.json). The [Mac bridge](../../../crates/glassloom/src/share/mac.m) keeps a typed URL whenever Foundation returns the identical address. If Foundation changes the query, Glassloom supplies the original text to the picker. The user's approved value stays intact.

| Reviewed query | Previous picker query | Revised item type |
| --- | --- | --- |
| `tag[]=a&tag[]=b` | `tag%5B%5D=a&tag%5B%5D=b` | Text |
| `filter=a\|b` | `filter=a%7Cb` | Text |
| `literal=%` | `literal=%25` | Text |
| `encoded=%5B1%5D` | Unchanged | URL |

The [replay](after.json) includes the seven accepted strings from the [shared Rust and Web fixtures](../../../crates/glassloom/tests/share-items.json) plus four queries supplied directly to the native boundary. All five ordinary or already escaped links retained URL types. The text samples include a multiline selection with whitespace and Unicode.

## Destination availability

For each payload the probe asked four AppKit services whether they could accept the item. Mail and Messages accepted all eleven. AirDrop and Reading List accepted the five typed links. The latter two ceased to be options for the three URLs now supplied as literal text. Other machines may offer different services.

The hidden availability probe measures eligibility only. In that probe no service performed a share. No recipient, clipboard, permissions prompt or visible share sheet was involved.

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

For the visible replay, use an unlocked Mac with Rust, Xcode and Accessibility access for the driver. Leave the pointer and keyboard idle until both apps close. The optional output path must be new. It receives only the four reports. The draft app and its working files live in a temporary directory.

```sh
python3 scripts/verify-share-mac.py --live --picker --output target/postcard-picker
python3 scripts/test_share_destination.py
```
