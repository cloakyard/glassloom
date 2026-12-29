#import <AppKit/AppKit.h>
#import <QuartzCore/CAMetalLayer.h>

// GPUI currently creates a normal NSWindow for WindowKind::Floating.
// Only opt-in utility scenes should float and hide when the app resigns.
void gpg_utility_window(void *host) {
    if (![NSThread isMainThread]) return;
    NSView *view = (__bridge NSView *)host;
    view.window.level = NSFloatingWindowLevel;
    view.window.hidesOnDeactivate = YES;
}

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

// Only validate the host here. GPUI wakes its own display source after
// the input handler, keeping interactive frames on one presentation path.
bool gpg_can_request_glass_frame(void *host, bool *two_drawables) {
    if (![NSThread isMainThread]) return false;
    NSView *view = (__bridge NSView *)host;
    if (!view.window.isKeyWindow || view.isHiddenOrHasHiddenAncestor ||
        view.inLiveResize || ![view.layer isKindOfClass:CAMetalLayer.class]) return false;
    NSUInteger limit = ((CAMetalLayer *)view.layer).maximumDrawableCount;
    *two_drawables = limit == 2;
    return limit == 2 || limit == 3;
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
