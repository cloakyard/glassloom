#import <AppKit/AppKit.h>
#import <QuartzCore/CAMetalLayer.h>

// Resolve the semantic color when AppKit draws the window. This lets the
// host follow appearance and desktop tint changes without baking a sampled
// wallpaper color into an opaque GPUI quad.
bool gpg_system_window_background(void *host) {
    if (![NSThread isMainThread]) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window || !view.layer || view.layer.opaque) return false;
    view.window.backgroundColor = NSColor.windowBackgroundColor;
    return true;
}

// WindowServer composites the native background after Metal has sampled
// the drawable. Resolve the semantic color in this view's appearance for
// glass that needs an in-scene backdrop.
bool gpg_window_backdrop(void *host, uint32_t *rgba) {
    if (![NSThread isMainThread]) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window) return false;
    __block NSColor *color;
    [view.effectiveAppearance performAsCurrentDrawingAppearance:^{
        color = [view.window.backgroundColor colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
    }];
    if (!color || color.alphaComponent < 1.) return false;
    *rgba = ((uint32_t)lround(fmin(1., fmax(0., color.redComponent)) * 255) << 24)
          | ((uint32_t)lround(fmin(1., fmax(0., color.greenComponent)) * 255) << 16)
          | ((uint32_t)lround(fmin(1., fmax(0., color.blueComponent)) * 255) << 8)
          | 0xff;
    return true;
}

// Coalesce with the current AppKit transaction. Never display synchronously
// while GPUI still holds the mutable view.
bool gpg_request_glass_frame(void *host, bool *two_drawables) {
    if (![NSThread isMainThread]) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window.isKeyWindow || view.isHiddenOrHasHiddenAncestor || !view.layer) return false;
    // AppKit transaction presentation with only two drawable slots can
    // strand a stale frame after rapid reversals. Report the live layer
    // so interactive updates can use the existing display link instead.
    if ([view.layer isKindOfClass:CAMetalLayer.class] &&
        ((CAMetalLayer *)view.layer).maximumDrawableCount == 2) {
        *two_drawables = true;
        return false;
    }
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
