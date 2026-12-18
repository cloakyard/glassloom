#import <AppKit/AppKit.h>

// Paint-only accessibility peers leave the GPUI view as first responder.
// Call after updating the label, value, visibility and clipped frame.
@interface GPGFocusPeer : NSView
- (void)updateKeyboardFocus:(BOOL)focused;
- (void)updateKeyboardFocus:(BOOL)focused target:(NSView *)target;
- (NSView *)glassloomFocusedElement;
@end
