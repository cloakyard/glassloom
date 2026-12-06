#import <AppKit/AppKit.h>
#import <QuartzCore/CALayer.h>

// Coalesce with the current AppKit transaction. Never display synchronously
// while GPUI still holds the mutable view.
bool gpg_request_glass_frame(void *host) {
    if (![NSThread isMainThread]) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window.isKeyWindow || view.isHiddenOrHasHiddenAncestor || !view.layer) return false;
    [view.layer setNeedsDisplay];
    return true;
}
