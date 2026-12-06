#import <AppKit/AppKit.h>
#import <QuartzCore/CAMetalLayer.h>

// Coalesce with the current AppKit transaction. Never display synchronously
// while GPUI still holds the mutable view.
bool gpg_request_glass_frame(void *host) {
    if (![NSThread isMainThread]) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window.isKeyWindow || view.isHiddenOrHasHiddenAncestor || !view.layer) return false;
    [view.layer setNeedsDisplay];
    return true;
}

// This affects only the host window's existing swap queue. Leave VSync,
// transaction presentation and GPUI's scheduling policy untouched.
bool gpg_set_glass_buffering(void *host, unsigned int limit) {
    if (![NSThread isMainThread] || (limit != 2 && limit != 3)) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window || ![view.layer isKindOfClass:CAMetalLayer.class]) return false;
    CAMetalLayer *layer = (CAMetalLayer *)view.layer;
    if (layer.maximumDrawableCount != limit) layer.maximumDrawableCount = limit;
    return layer.maximumDrawableCount == limit;
}
