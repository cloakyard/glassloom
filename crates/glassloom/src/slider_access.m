#import "focus_access.h"

// This view participates only in accessibility. GPUI owns drawing and input.
typedef void (*SliderAction)(void *, int, double);
@class GPGStepperArrow;
@interface GPGGlassSliderPeer : GPGFocusPeer <NSAccessibilitySlider>
@property(nonatomic) void *context;
@property(nonatomic) SliderAction bridge;
@property(nonatomic) BOOL available, incrementor, splitter, vertical;
@property(nonatomic) double minimum, maximum, current;
@property(nonatomic, copy) NSString *name;
@property(nonatomic, strong) GPGStepperArrow *up, *down;
- (BOOL)send:(int)operation value:(double)value;
@end

// Use virtual children so the underlying GPUI view keeps all pointer input.
@interface GPGStepperArrow : NSAccessibilityElement
@property(nonatomic, weak) GPGGlassSliderPeer *peer;
@property(nonatomic) BOOL increment;
@end

@implementation GPGStepperArrow
- (id)accessibilityParent { return self.peer; }
- (NSString *)accessibilityRole { return NSAccessibilityButtonRole; }
- (NSString *)accessibilitySubrole {
    return self.increment ? NSAccessibilityIncrementArrowSubrole : NSAccessibilityDecrementArrowSubrole;
}
- (NSRect)accessibilityFrame {
    NSRect frame = self.peer.accessibilityFrame;
    frame.size.height /= 2;
    if (self.increment) frame.origin.y += frame.size.height;
    return frame;
}
- (BOOL)isAccessibilityEnabled {
    GPGGlassSliderPeer *peer = self.peer;
    return peer.available && !peer.hidden &&
        (self.increment ? peer.current < peer.maximum : peer.current > peer.minimum);
}
- (BOOL)accessibilityPerformPress {
    return self.isAccessibilityEnabled && [self.peer send:self.increment ? 1 : 2 value:0];
}
@end

@implementation GPGGlassSliderPeer
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole {
    if (self.splitter) return NSAccessibilitySplitterRole;
    return self.incrementor ? NSAccessibilityIncrementorRole : NSAccessibilitySliderRole;
}
- (NSArray *)accessibilityChildren {
    return self.incrementor ? @[self.up, self.down] : [super accessibilityChildren];
}
- (id)accessibilityIncrementButton { return self.up; }
- (id)accessibilityDecrementButton { return self.down; }
- (NSString *)accessibilityLabel { return self.name; }
- (BOOL)isAccessibilityEnabled { return self.available; }
- (id)accessibilityMinValue { return @(self.minimum); }
- (id)accessibilityMaxValue { return @(self.maximum); }
- (id)accessibilityValue { return @(self.current); }
- (NSAccessibilityOrientation)accessibilityOrientation {
    return (self.incrementor || self.vertical) ? NSAccessibilityOrientationVertical : NSAccessibilityOrientationHorizontal;
}
- (BOOL)send:(int)operation value:(double)value {
    if (!self.available || self.hidden || !self.bridge) return NO;
    glass_request_accessibility_display(self);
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
    if (incrementor) {
        peer.up = [GPGStepperArrow new];
        peer.down = [GPGStepperArrow new];
        peer.up.peer = peer;
        peer.down.peer = peer;
        peer.up.increment = YES;
        peer.incrementor = YES;
    }
    peer.context = context;
    peer.bridge = action;
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}

void gpg_slider_update(void *ptr, const uint8_t *label, size_t length,
                       double x, double y, double w, double h, double min, double max, double value,
                       bool enabled, bool focused, bool splitter, bool vertical) {
    GPGGlassSliderPeer *peer = (__bridge GPGGlassSliderPeer *)ptr;
    BOOL changed = peer.name && peer.current != value;
    peer.name = [[NSString alloc] initWithBytes:label length:length encoding:NSUTF8StringEncoding];
    peer.splitter = splitter;
    peer.vertical = vertical;
    peer.available = enabled;
    peer.minimum = min;
    peer.maximum = max;
    peer.current = value;
    peer.hidden = w <= 0 || h <= 0;
    NSView *host = peer.superview;
    NSRect frame = NSMakeRect(x, host.isFlipped ? y : NSHeight(host.bounds)-y-h, MAX(w,0), MAX(h,0));
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    [peer updateKeyboardFocus:enabled && focused];
    if (changed && !peer.hidden) NSAccessibilityPostNotification(peer, NSAccessibilityValueChangedNotification);
}

void gpg_slider_drop(void *ptr) {
    GPGGlassSliderPeer *peer = (__bridge_transfer GPGGlassSliderPeer *)ptr;
    peer.bridge = NULL;
    [peer removeFromSuperview];
}
