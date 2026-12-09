#import <AppKit/AppKit.h>

// Reserve the trailing actions in the native titlebar while GPUI handles input.
@interface GlassToolbarAreaView : NSView
@end
@implementation GlassToolbarAreaView
- (BOOL)mouseDownCanMoveWindow { return NO; }
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityElement { return NO; }
@end

@interface GlassToolbarArea : NSObject
@property(nonatomic, weak) NSView *host;
@property(nonatomic, weak) NSWindow *installedWindow;
@property(nonatomic, strong) NSTitlebarAccessoryViewController *item;
@end

@implementation GlassToolbarArea
- (void)detach {
    NSWindow *window = self.installedWindow;
    if (window) {
        NSUInteger index = [window.titlebarAccessoryViewControllers indexOfObjectIdenticalTo:self.item];
        if (index != NSNotFound) [window removeTitlebarAccessoryViewControllerAtIndex:index];
    }
    self.installedWindow = nil;
}
@end

void *glass_toolbar_area_new(void *host) {
    GlassToolbarArea *area = [GlassToolbarArea new];
    area.host = (__bridge NSView *)host;
    return (__bridge_retained void *)area;
}

void glass_toolbar_area_update(void *ptr, const double *rect) {
    GlassToolbarArea *area = (__bridge GlassToolbarArea *)ptr;
    NSView *host = area.host;
    NSWindow *window = host.window;
    NSRect frame = NSMakeRect(rect[0], host.isFlipped ? rect[1] : NSHeight(host.bounds)-rect[1]-rect[3],
                              rect[2], rect[3]);
    NSRect actions = [host convertRect:frame toView:nil];
    NSRect content = [window.contentView convertRect:window.contentView.bounds toView:nil];
    CGFloat top = NSMaxY(content), bottom = NSMaxY(window.contentLayoutRect);
    NSRect titlebar = NSMakeRect(NSMinX(content), bottom, NSWidth(content), MAX(0, top-bottom));
    if (!window.titlebarAppearsTransparent || !(window.styleMask & NSWindowStyleMaskFullSizeContentView)
        || !NSIntersectsRect(titlebar, actions)) {
        [area detach];
        return;
    }
    NSSize size = NSMakeSize(NSMaxX(content)-NSMinX(actions), NSHeight(titlebar));
    if (area.installedWindow != window) {
        [area detach];
        if (!area.item) {
            area.item = [NSTitlebarAccessoryViewController new];
            area.item.view = [[GlassToolbarAreaView alloc] initWithFrame:(NSRect){NSZeroPoint, size}];
            area.item.layoutAttribute = NSLayoutAttributeRight;
        }
        [window addTitlebarAccessoryViewController:area.item];
        area.installedWindow = window;
        // GPUI hides accessories when installing its custom tab bar.
        area.item.view.hidden = NO;
    }
    if (!NSEqualSizes(size, area.item.view.frame.size)) [area.item.view setFrameSize:size];
}

void glass_toolbar_area_drop(void *ptr) {
    GlassToolbarArea *area = (__bridge_transfer GlassToolbarArea *)ptr;
    [area detach];
}
