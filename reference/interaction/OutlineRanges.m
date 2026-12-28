// Build this fixture as a single translation unit with the production bridge.
// The synthetic model counts label requests, including accidental full reads.
#import "../../crates/glassloom/src/outline_access.m"
#import <ApplicationServices/ApplicationServices.h>

enum { Total = 100000 };
static NSUInteger reads;

static void require(BOOL ok, const char *message) {
    if (!ok) {
        fprintf(stderr, "%s\n", message);
        exit(1);
    }
}
static bool fetchRow(void *context, void *node, NSUInteger index, NSUInteger idValue, bool retained) {
    // Bound the cost of a failing test, even when AppKit requests all rows.
    if (++reads > 16) {
        fprintf(stderr, "Unexpected fetch %lu at index %lu\n", reads, index);
        return false;
    }
    NSLog(@"fetch %lu", index);
    NSString *label = [NSString stringWithFormat:@"Item %lu", index+1];
    OutlineRecord record = { .kind=Row, .row=index+1, .index=index,
                             .text=(const uint8_t *)label.UTF8String, .length=label.length };
    glass_outline_describe(node, &record);
    return true;
}
static void action(void *context, uint8_t event, NSUInteger key, NSUInteger index, double x, double y) {
    NSLog(@"action %u key %lu index %lu reads %lu", event, key, index, reads);
}
static id value(AXUIElementRef node, CFStringRef attr) {
    CFTypeRef result = NULL;
    AXUIElementCopyAttributeValue(node, attr, &result);
    return CFBridgingRelease(result);
}
static id findRangeOutline(AXUIElementRef node, int depth) {
    if (depth > 6) return nil;
    if ([value(node, kAXRoleAttribute) isEqual:@"AXOutline"]) return (__bridge id)node;
    for (id child in value(node, kAXChildrenAttribute)) {
        id found = findRangeOutline((__bridge AXUIElementRef)child, depth+1);
        if (found) return found;
    }
    return nil;
}
static NSArray *page(AXUIElementRef tree, CFIndex start, CFIndex length) {
    CFArrayRef result = NULL;
    AXError status = AXUIElementCopyAttributeValues(tree, CFSTR("AXRows"), start, length, &result);
    require(status == kAXErrorSuccess, "Could not read AXRows");
    return CFBridgingRelease(result);
}
static void inspect(pid_t pid) {
    AXUIElementRef app = AXUIElementCreateApplication(pid);
    id found = nil;
    for (int i = 0; i < 100 && !found; ++i) {
        found = findRangeOutline(app, 0);
        if (!found) [NSThread sleepForTimeInterval:0.1];
    }
    require(found != nil, "Missing AXOutline");
    AXUIElementRef tree = (__bridge AXUIElementRef)found;
    CFIndex count = 0;
    AXError status = AXUIElementGetAttributeValueCount(tree, CFSTR("AXRows"), &count);
    require(status == kAXErrorSuccess && count == Total, "Incorrect AXRows count");
    NSArray *end = page(tree, count-3, 3);
    require(end.count == 3, "Missing final page");
    for (NSUInteger i = 0; i < end.count; ++i) {
        AXUIElementRef row = (__bridge AXUIElementRef)end[i];
        NSString *name = value(row, kAXDescriptionAttribute) ?: value(row, kAXTitleAttribute);
        require([name isEqual:[NSString stringWithFormat:@"Item %lu", Total-2+i]], "Incorrect row label");
        NSLog(@"read %@", name);
    }
    AXUIElementRef last = (__bridge AXUIElementRef)end.lastObject;
    NSArray *repeat = page(tree, count-1, 1);
    require(repeat.count == 1 && CFEqual(last, (__bridge CFTypeRef)repeat.lastObject), "Replaced last row");
    require(AXUIElementPerformAction(last, CFSTR("AXScrollToVisible")) == kAXErrorSuccess, "Cannot reveal last row");
    require(AXUIElementPerformAction(last, kAXPressAction) == kAXErrorSuccess, "Cannot press last row");
    NSLog(@"count %ld, retained last row, scroll and press succeeded", count);
    CFRelease(app);
}
// Exercise the real native snapshot without needing AX authorization.
// A drag can redraw every visible row without changing which IDs are selected.
static void checkSelectionReuse(void *peer, NSRect rect) {
    GlassOutline *tree = (__bridge GlassOutline *)peer;
    NSUInteger pairs[1024][2];
    for (NSUInteger i = 0; i < 1024; i++) {
        pairs[i][0] = i + 8;
        pairs[i][1] = i + 9;
    }
    const uint8_t *label = (const uint8_t *)"Rows";
    glass_outline_update(peer, label, 4, rect, Total, false, NULL, 0, pairs, 1024, false);
    NSData *snapshot = tree.selection;
    require(snapshot.length == sizeof(pairs), "Missing initial selection");
    for (int i = 0; i < 120; i++) {
        rect.size.width += 1;
        glass_outline_update(peer, label, 4, rect, Total, false, NULL, 0, NULL, 0, true);
        require(tree.selection == snapshot, "Replaced selection during resize");
    }
    pairs[0][0] = 1;
    pairs[0][1] = 2;
    glass_outline_update(peer, label, 4, rect, Total, false, NULL, 0, pairs, 1024, false);
    require(![tree.selection isEqualToData:snapshot] &&
            [tree.selection isEqualToData:[NSData dataWithBytes:pairs length:sizeof(pairs)]],
            "Retained stale row IDs after replacement");
    glass_outline_update(peer, label, 4, rect, Total, false, NULL, 0, NULL, 0, false);
    require(tree.selection.length == 0 && reads == 0, "Failed to clear selection lazily");
    printf("1024 selected rows, 120 resizes, replacement and clear, 0 row fetches\n");
}

int main(int argc, char **argv) {
    @autoreleasepool {
        bool selectionTest = argc == 2 && !strcmp(argv[1], "--check-selection");
        if (argc > 1 && !selectionTest) {
            if (AXIsProcessTrusted()) inspect(atoi(argv[1]));
            else NSLog(@"External AX unavailable");
            return 0;
        }
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        NSRect rect = NSMakeRect(0,0,340,250);
        NSWindow *w = [[NSWindow alloc] initWithContentRect:rect styleMask:NSWindowStyleMaskTitled
                                                  backing:NSBackingStoreBuffered defer:NO];
        void *peer = glass_outline_new((__bridge void *)w.contentView, NULL, action, fetchRow);
        glass_outline_update(peer, (const uint8_t *)"Rows", 4, rect, Total, false, NULL, 0, NULL, 0, false);
        if (selectionTest) {
            checkSelectionReuse(peer, rect);
            glass_outline_drop(peer);
            return 0;
        }
        [w center];
        [w makeKeyAndOrderFront:nil];
        [NSApp activateIgnoringOtherApps:YES];
        [NSApp run];
        glass_outline_drop(peer);
    }
}
