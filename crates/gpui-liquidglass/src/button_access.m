#import <AppKit/AppKit.h>

bool gpg_reduce_motion(void) {
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
}

typedef void (*GlassAXAction)(void *, bool);

// GPUI 0.2.2 paints the button and owns all mouse and keyboard input. This peer
// exposes its visible bounds and action through AppKit's accessibility tree.
@interface GPGGlassButtonPeer : NSView <NSAccessibilityButton>
@property(nonatomic) void *context;
@property(nonatomic) GlassAXAction bridge;
@property(nonatomic) BOOL available;
@property(nonatomic) BOOL keyboardFocused;
@property(nonatomic, copy) NSString *name;
@end

@implementation GPGGlassButtonPeer
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilityButtonRole; }
- (NSString *)accessibilityLabel { return self.name; }
- (BOOL)isAccessibilityFocused { return self.keyboardFocused; }
- (BOOL)isAccessibilityEnabled { return self.available; }
- (BOOL)accessibilityPerformPress {
    if (!self.available || self.hidden || !self.bridge) return NO;
    self.bridge(self.context, false);
    return YES;
}
- (void)setAccessibilityFocused:(BOOL)focused {
    if (focused && self.available && !self.hidden && self.bridge) self.bridge(self.context, true);
}
@end

void *gpg_button_peer_new(void *host, void *context, GlassAXAction action) {
    GPGGlassButtonPeer *peer = [[GPGGlassButtonPeer alloc] initWithFrame:NSZeroRect];
    peer.context = context;
    peer.bridge = action;
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}

void gpg_button_peer_update(void *ptr, const uint8_t *label, size_t length,
                            double x, double y, double w, double h, bool enabled, bool focused) {
    GPGGlassButtonPeer *peer = (__bridge GPGGlassButtonPeer *)ptr;
    NSString *name = [[NSString alloc] initWithBytes:label length:length encoding:NSUTF8StringEncoding];
    peer.name = name;
    peer.available = enabled;
    peer.hidden = w <= 0 || h <= 0;
    NSView *host = peer.superview;
    NSRect frame = NSMakeRect(x, host.isFlipped ? y : NSHeight(host.bounds)-y-h, MAX(w,0), MAX(h,0));
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    peer.keyboardFocused = focused;
}
void gpg_button_peer_drop(void *ptr) {
    GPGGlassButtonPeer *peer = (__bridge_transfer GPGGlassButtonPeer *)ptr;
    peer.bridge = NULL;
    [peer removeFromSuperview];
}
