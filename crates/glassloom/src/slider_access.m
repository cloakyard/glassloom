#import <AppKit/AppKit.h>

// This view participates only in accessibility. GPUI owns drawing and input.
typedef void (*SliderAction)(void *, int, double);
@interface GPGGlassSliderPeer : NSView <NSAccessibilitySlider>
@property(nonatomic) void *context;
@property(nonatomic) SliderAction bridge;
@property(nonatomic) BOOL available, incrementor;
@property(nonatomic) BOOL keyboardFocused;
@property(nonatomic) double minimum, maximum, current;
@property(nonatomic, copy) NSString *name;
@end

@implementation GPGGlassSliderPeer
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { return self.incrementor ? NSAccessibilityIncrementorRole : NSAccessibilitySliderRole; }
- (NSString *)accessibilityLabel { return self.name; }
- (BOOL)isAccessibilityFocused { return self.keyboardFocused; }
- (BOOL)isAccessibilityEnabled { return self.available; }
- (id)accessibilityMinValue { return @(self.minimum); }
- (id)accessibilityMaxValue { return @(self.maximum); }
- (id)accessibilityValue { return @(self.current); }
- (NSAccessibilityOrientation)accessibilityOrientation { return self.incrementor ? NSAccessibilityOrientationVertical : NSAccessibilityOrientationHorizontal; }
- (BOOL)send:(int)operation value:(double)value {
    if (!self.available || self.hidden || !self.bridge) return NO;
    self.bridge(self.context, operation, value);
    return YES;
}
- (void)setAccessibilityFocused:(BOOL)focused { if (focused) [self send:0 value:0]; }
- (BOOL)accessibilityPerformIncrement { return [self send:1 value:0]; }
- (BOOL)accessibilityPerformDecrement { return [self send:2 value:0]; }
- (void)setAccessibilityValue:(id)value {
    if ([value isKindOfClass:NSNumber.class] && isfinite([value doubleValue]))
        [self send:3 value:[value doubleValue]];
}
@end

void *gpg_slider_new(void *host, bool incrementor, void *context, SliderAction action) {
    GPGGlassSliderPeer *peer = [[GPGGlassSliderPeer alloc] initWithFrame:NSZeroRect];
    peer.incrementor = incrementor;
    peer.context = context;
    peer.bridge = action;
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}

void gpg_slider_update(void *ptr, const uint8_t *label, size_t length,
                       double x, double y, double w, double h, double min, double max, double value,
                       bool enabled, bool focused) {
    GPGGlassSliderPeer *peer = (__bridge GPGGlassSliderPeer *)ptr;
    BOOL changed = peer.name && peer.current != value;
    peer.name = [[NSString alloc] initWithBytes:label length:length encoding:NSUTF8StringEncoding];
    peer.available = enabled;
    peer.keyboardFocused = focused;
    peer.minimum = min;
    peer.maximum = max;
    peer.current = value;
    peer.hidden = w <= 0 || h <= 0;
    NSView *host = peer.superview;
    NSRect frame = NSMakeRect(x, host.isFlipped ? y : NSHeight(host.bounds)-y-h, MAX(w,0), MAX(h,0));
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    if (changed) NSAccessibilityPostNotification(peer, NSAccessibilityValueChangedNotification);
}

void gpg_slider_drop(void *ptr) {
    GPGGlassSliderPeer *peer = (__bridge_transfer GPGGlassSliderPeer *)ptr;
    peer.bridge = NULL;
    [peer removeFromSuperview];
}
