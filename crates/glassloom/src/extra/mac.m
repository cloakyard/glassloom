#import <AppKit/AppKit.h>

typedef struct { double x, y; bool held; } GlassStatusAnchor;
typedef void (*GlassStatusPress)(const void *, GlassStatusAnchor);

@interface GlassStatusTarget : NSObject
@property(nonatomic, strong) NSStatusItem *item;
@property(nonatomic) const void *context;
@property(nonatomic) GlassStatusPress press;
@end

@implementation GlassStatusTarget
- (void)activate:(id)sender {
    NSStatusBarButton *button = self.item.button;
    NSRect frame = [button.window convertRectToScreen:[button convertRect:button.bounds toView:nil]];
    if (_context) _press(_context, (GlassStatusAnchor){NSMinX(frame), NSMinY(frame),
        NSApp.currentEvent.type == NSEventTypeLeftMouseUp && (NSEvent.pressedMouseButtons & 1)});
}
@end

void *glass_status_create(const uint8_t *bytes, size_t length, const void *context, GlassStatusPress press) {
    GlassStatusTarget *target = [GlassStatusTarget new];
    target.item = [NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
    NSStatusBarButton *button = target.item.button;
    if (!button) {
        if (target.item) [NSStatusBar.systemStatusBar removeStatusItem:target.item];
        return NULL;
    }
    target.context = context;
    target.press = press;
    button.title = [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding];
    button.target = target;
    button.action = @selector(activate:);
    [button sendActionOn:NSEventMaskLeftMouseUp | NSEventMaskRightMouseUp];
    return (__bridge_retained void *)target;
}

void glass_status_remove(void *handle) {
    GlassStatusTarget *target = (__bridge_transfer GlassStatusTarget *)handle;
    target.context = NULL;
    target.item.button.target = nil;
    target.item.button.action = NULL;
    [NSStatusBar.systemStatusBar removeStatusItem:target.item];
}

// AppKit screen coordinates keep each display's origin and scale. The
// NSPanel itself is GPUI's nonactivating PopUp, including its event loop.
bool glass_status_position(void *view, GlassStatusAnchor anchor, bool menu) {
    NSWindow *panel = ((__bridge NSView *)view).window;
    if (![panel isKindOfClass:NSPanel.class]) return false;
    for (NSScreen *screen in NSScreen.screens) {
        if (!NSPointInRect(NSMakePoint(anchor.x, anchor.y), screen.frame)) continue;
        NSRect visible = screen.visibleFrame;
        NSRect frame = panel.frame;
        if (frame.size.width > visible.size.width) return false;
        // SwiftUI status menus extend 5 pt to the leading side and start
        // 1 pt below the menu bar. A custom panel starts flush, 2 pt below.
        frame.origin.x = MAX(NSMinX(visible), MIN(anchor.x - (menu ? 5 : 0), NSMaxX(visible) - frame.size.width));
        frame.origin.y = MIN(anchor.y, NSMaxY(visible)) - frame.size.height - (menu ? 1 : 2);
        if (NSMinY(frame) < NSMinY(visible)) return false;
        panel.hidesOnDeactivate = NO;
        panel.hasShadow = YES;
        [panel setFrame:frame display:YES];
        [panel makeKeyAndOrderFront:nil];
        // A denied key request must not leave an empty floating panel.
        if (!panel.isKeyWindow) [panel orderOut:nil];
        return panel.isKeyWindow;
    }
    return false;
}

// The system status bar owns the original mouse sequence. Its drag and
// release never enter GPUI's event queue. Listen only for that gesture
// while the detached command menu is key. Custom panels need no monitor.
@interface GlassStatusDrag : NSObject
@property(nonatomic, strong) id monitor;
@end

@implementation GlassStatusDrag
- (void)stop {
    id token = _monitor;
    _monitor = nil;
    if (token) [NSEvent removeMonitor:token];
}
@end

typedef void (*GlassStatusMove)(const void *, double, double, bool);

void *glass_status_track(void *view, const void *context, GlassStatusMove send) {
    __weak NSWindow *window = ((__bridge NSView *)view).window;
    if (!window.isKeyWindow || !(NSEvent.pressedMouseButtons & 1)) return NULL;
    GlassStatusDrag *drag = [GlassStatusDrag new];
    __weak GlassStatusDrag *weak = drag;
    NSEventMask mask = NSEventMaskLeftMouseDragged | NSEventMaskLeftMouseUp | NSEventMaskLeftMouseDown;
    drag.monitor = [NSEvent addGlobalMonitorForEventsMatchingMask:mask handler:^(NSEvent *event) {
        GlassStatusDrag *owner = weak;
        if (!owner.monitor) return;
        NSWindow *panel = window;
        NSPoint screen = event.locationInWindow;
        NSPoint p = [panel convertPointFromScreen:screen];
        bool cancel = !panel.isKeyWindow || event.type == NSEventTypeLeftMouseDown;
        bool end = cancel || event.type == NSEventTypeLeftMouseUp;
        if (end) {
            [owner stop];
            if ([NSWindow windowNumberAtPoint:screen belowWindowWithWindowNumber:0] != panel.windowNumber)
                cancel = true;
        }
        if (cancel) send(context, -1, -1, true);
        else send(context, p.x, panel.contentView.bounds.size.height - p.y, end);
    }];
    if (!(NSEvent.pressedMouseButtons & 1)) [drag stop];
    return drag.monitor ? (__bridge_retained void *)drag : NULL;
}

void glass_status_untrack(void *drag) {
    GlassStatusDrag *owner = (__bridge_transfer GlassStatusDrag *)drag;
    [owner stop];
}
