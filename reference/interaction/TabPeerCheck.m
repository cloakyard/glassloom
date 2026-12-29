// Exercise retained AppKit elements when the flat bar changes under a client.
// The test uses an unshown window and needs no external accessibility permission.
#import "navigation/access.m"
#include <assert.h>
#define ABSENT NSUIntegerMax
#define REPORT(label) NSLog(@"%@ passed", @#label)
// Count explicit invalidations without waiting for an unshown window to draw.
@interface HostLayer : CALayer
@property(nonatomic) NSUInteger requests;
@end
@implementation HostLayer
- (void)setNeedsDisplay {
    ++_requests;
    [super setNeedsDisplay];
}
@end

static NSUInteger priorIndex;
static NSUInteger count;
static bool pressCheck(void *context, NSUInteger index) {
    assert(context == &count);
    priorIndex = index;
    ++count;
    return true;
}
int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        NSWindow *w = [[NSWindow alloc] initWithContentRect:NSMakeRect(10, 30, 640, 400)
            styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
        NSView *host = w.contentView;
        HostLayer *layer = [HostLayer layer];
        host.layer = layer;
        host.wantsLayer = YES;
        void *handle = glass_tabs_new((__bridge void*)host, &count, pressCheck);
        GlassFlatTabGroup *group = (__bridge GlassFlatTabGroup*)handle;
        GlassTabRecord before[] = {
            { NSMakeRect(15, 25, 70, 21), (uint8_t*)"Shared", 6, ABSENT },
            { NSMakeRect(85, 25, 123, 21), (uint8_t*)"Shared", 6, ABSENT },
            { NSMakeRect(208, 25, 146, 21), (uint8_t*)"🌊 Surf", 9, ABSENT },
        };
        NSRect frame = NSMakeRect(10, 20, 360, 300);
        glass_tabs_update(handle, frame, before, 3, 0, NULL, 0, false);
        assert(NSEqualRects(group.frame, NSMakeRect(10, 80, 360, 300)));
        assert(group.accessibilityChildren.count == 3 && group.accessibilityTabs.count == 3 && group.accessibilitySelectedChildren.count == 1);
        assert([group.accessibilityRole isEqual:NSAccessibilityTabGroupRole]);
        GlassFlatTab *a = group.accessibilityTabs[0], *b = group.accessibilityTabs[1], *c = group.accessibilityTabs[2];
        assert([a.accessibilityRole isEqual:NSAccessibilityRadioButtonRole]);
        assert([a.accessibilityValue isEqual:@YES] && [b.accessibilityValue isEqual:@NO]);
        assert([c.accessibilityLabel isEqual:@"🌊 Surf"]);
        assert(NSEqualRects(b.frame, NSMakeRect(75, 5, 123, 21)));
        assert(![group hitTest:NSMakePoint(15, 90)]);
        NSRect outer = [w convertRectToScreen:NSMakeRect(10, 80, 360, 300)];
        NSRect cell = [w convertRectToScreen:NSMakeRect(85, 354, 123, 21)];
        assert(NSEqualRects(group.accessibilityFrame, outer));
        assert(NSEqualRects(b.accessibilityFrame, cell));
        assert([group accessibilityHitTest:NSMakePoint(NSMidX(cell), NSMidY(cell))] == b);
        assert(![group accessibilityHitTest:NSMakePoint(NSMidX(outer), NSMidY(outer))]);
        assert([host hitTest:NSMakePoint(90, 370)] == host);
        REPORT(screen_frames_and_hit_testing);
        // An external client can act without pointer input to wake GPUI.
        layer.requests = 0;
        assert([b accessibilityPerformPress] && priorIndex == 1 && count == 1);
        assert(layer.requests == 1);
        REPORT(idle_host_repaint);
        REPORT(identity_and_bounds);

        GlassTabRecord after[] = {
            { NSMakeRect(15, 25, 80, 21), (uint8_t*)"New", 3, 2 },
            { NSMakeRect(95, 25, 132, 21), (uint8_t*)"Shared", 6, 0 },
        };
        glass_tabs_update(handle, frame, after, 2, 1, (uint8_t*)"Logbook", 7, true);
        assert([group.accessibilityLabel isEqual:@"Logbook"]);
        assert(a.isAccessibilityFocused && !c.isAccessibilityFocused);
        REPORT(named_section_and_focus);
        assert(group.accessibilityTabs[0] == c && group.accessibilityTabs[1] == a);
        assert([c.accessibilityLabel isEqual:@"New"] && [a.accessibilityValue isEqual:@YES]);
        assert(![b accessibilityPerformPress] && count == 1 && b.superview == nil);
        assert([c accessibilityPerformPress] && priorIndex == 0 && count == 2);
        REPORT(retained_reorder_and_removal);
        after[0].previous = 0;
        after[1].previous = 1;
        glass_tabs_update(handle, NSMakeRect(110, 20, 80, 100), after, 2, ABSENT, NULL, 0, false);
        assert(!group.accessibilityLabel && !a.isAccessibilityFocused);
        assert(group.accessibilityTabs.count == 1 && group.accessibilitySelectedChildren.count == 0);
        layer.requests = 0;
        assert(![c accessibilityPerformPress] && count == 2);
        assert(layer.requests == 0);
        assert([a.accessibilityValue isEqual:@NO]);
        assert(NSEqualRects(a.frame, NSMakeRect(0, 5, 80, 21)));
        REPORT(clipping_and_no_selection);
        glass_tabs_update(handle, NSZeroRect, after, 2, 0, NULL, 0, false);
        assert(group.accessibilityTabs.count == 0 && ![a accessibilityPerformPress]);
        glass_tabs_update(handle, frame, after, 2, 0, NULL, 0, false);
        after[0].previous = ABSENT;
        glass_tabs_update(handle, frame, after, 2, 0, NULL, 0, false);
        GlassFlatTab *replacement = group.accessibilityTabs[0];
        assert(replacement != c && replacement.isAccessibilitySelected && ![c accessibilityPerformPress]);
        assert([c.accessibilityLabel isEqual:replacement.accessibilityLabel]);
        assert([replacement accessibilityPerformPress] && count == 3 && priorIndex == 0);
        REPORT(same_label_new_key);
        glass_tabs_drop(handle);
        assert(![c accessibilityPerformPress] && ![a accessibilityPerformPress]);
        assert(![replacement accessibilityPerformPress] && count == 3);
        assert(!group.superview && !group.press && !group.context && !w.visible);
        REPORT(hidden_and_detached);
    }
}
