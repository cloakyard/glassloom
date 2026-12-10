#import <AppKit/AppKit.h>

// A separate read-only peer avoids inheriting slider actions or keyboard focus.
@interface GlassIndicatorPeer : NSView
@property(nonatomic, copy) NSString *name;
@property(nonatomic) double minimum, maximum, current;
@property(nonatomic) BOOL gauge, busy;
@end

@implementation GlassIndicatorPeer
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { if (self.busy) return NSAccessibilityBusyIndicatorRole; return self.gauge ? NSAccessibilityLevelIndicatorRole : NSAccessibilityProgressIndicatorRole; }
- (NSString *)accessibilityLabel { return self.name; }
- (id)accessibilityValue { return @(self.current); }
- (id)accessibilityMinValue { return self.busy ? nil : @(self.minimum); }
- (id)accessibilityMaxValue { return self.busy ? nil : @(self.maximum); }
- (BOOL)isAccessibilitySelectorAllowed:(SEL)selector {
    if (selector == @selector(setAccessibilityValue:)) return NO;
    return [super isAccessibilitySelectorAllowed:selector];
}
@end

void *glass_indicator_new(void *host) {
    GlassIndicatorPeer *peer = [[GlassIndicatorPeer alloc] initWithFrame:NSZeroRect];
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}

void glass_indicator_update(void *ptr, const uint8_t *name, size_t length, const double *frame,
                            double minimum, double maximum, double current, bool gauge, bool busy) {
    GlassIndicatorPeer *peer = (__bridge GlassIndicatorPeer *)ptr;
    BOOL roleChanged = peer.name && (peer.busy != busy || peer.gauge != gauge);
    BOOL changed = peer.name && (roleChanged || peer.current != current);
    peer.name = [[NSString alloc] initWithBytes:name length:length encoding:NSUTF8StringEncoding];
    peer.minimum = minimum;
    peer.maximum = maximum;
    peer.current = current;
    peer.gauge = gauge;
    peer.busy = busy;
    peer.hidden = frame[2] <= 0 || frame[3] <= 0;
    NSView *host = peer.superview;
    NSRect rect = NSMakeRect(frame[0], host.isFlipped ? frame[1] : NSHeight(host.bounds)-frame[1]-frame[3],
                             MAX(frame[2], 0), MAX(frame[3], 0));
    if (!NSEqualRects(peer.frame, rect)) peer.frame = rect;
    if (roleChanged) NSAccessibilityPostNotification(peer, NSAccessibilityLayoutChangedNotification);
    if (changed) NSAccessibilityPostNotification(peer, NSAccessibilityValueChangedNotification);
}

void glass_indicator_drop(void *ptr) {
    GlassIndicatorPeer *peer = (__bridge_transfer GlassIndicatorPeer *)ptr;
    [peer removeFromSuperview];
}
