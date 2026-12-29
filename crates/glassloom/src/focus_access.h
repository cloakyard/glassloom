#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>

// AX actions can arrive while GPUI's display link is idle. Queue one
// coalescible paint before the callback, which may remove the peer. For
// nested controls pass the group mounted directly on the GPUI host view.
static inline void glass_request_accessibility_display(NSView *peer) {
    [peer.superview.layer setNeedsDisplay];
}

// Paint-only accessibility peers leave the GPUI view as first responder.
// Call after updating the label, value, visibility and clipped frame.
@interface GPGFocusPeer : NSView
- (void)updateKeyboardFocus:(BOOL)focused;
- (void)updateKeyboardFocus:(BOOL)focused target:(NSView *)target;
- (NSView *)glassloomFocusedElement;
@end
