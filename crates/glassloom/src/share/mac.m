#import <AppKit/AppKit.h>
#import <objc/runtime.h>

typedef void (*GlassShareReply)(void *, bool);
static char pickerKey;

@interface GlassShareDelegate : NSObject <NSSharingServicePickerDelegate>
@property(nonatomic, weak) NSView *host;
@property(nonatomic, strong) NSSharingServicePicker *picker;
@property(nonatomic) void *context;
@property(nonatomic) GlassShareReply reply;
@end

@implementation GlassShareDelegate
- (void)sharingServicePicker:(NSSharingServicePicker *)picker
    didChooseSharingService:(NSSharingService *)service {
    if (!_context || picker != _picker) return;
    void *context = _context;
    GlassShareReply reply = _reply;
    _context = NULL;
    // Completing the Rust sender can wake a consumer that starts the next
    // share immediately. Only release our own slot, before waking it.
    NSView *host = _host;
    BOOL current = host && objc_getAssociatedObject(host, &pickerKey) == self;
    if (current) objc_setAssociatedObject(host, &pickerKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    // Clearing the association can release this delegate. Use only locals.
    reply(context, current && service != nil);
}
- (void)dealloc {
    if (_context) _reply(_context, false);
}
@end

// GPUI uses top-left logical points. The review sheet has closed by now,
// so attach the picker to the visible opener, never to the sheet action.
static NSRect glass_share_anchor(NSRect bounds, BOOL flipped, const double *source) {
    if (source && isfinite(source[0]) && isfinite(source[1]) &&
        isfinite(source[2]) && isfinite(source[3]) && source[2] > 0 && source[3] > 0) {
        CGFloat y = flipped ? source[1] : NSHeight(bounds) - source[1] - source[3];
        NSRect face = NSMakeRect(NSMinX(bounds) + source[0], NSMinY(bounds) + y, source[2], source[3]);
        NSRect clipped = NSIntersectionRect(bounds, face);
        if (!NSIsEmptyRect(clipped)) return clipped;
    }
    return NSMakeRect(NSMidX(bounds), NSMidY(bounds), 1, 1);
}

bool glass_show_share_picker(void *view, const uint8_t *bytes, size_t length, bool web,
                             const double *source, void *context, GlassShareReply reply) {
    NSView *host = (__bridge NSView *)view;
    if (!host.window || objc_getAssociatedObject(host, &pickerKey)) return false;
    NSString *text = [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding];
    if (!text) return false;
    // Foundation can rewrite literal brackets, pipes and percent signs
    // in a reviewed query. Only use a typed URL if it preserves the exact
    // string. Otherwise offer the approved bytes to text services.
    NSURL *url = web ? [NSURL URLWithString:text] : nil;
    id item = [url.absoluteString isEqualToString:text] ? (id)url : text;
    GlassShareDelegate *delegate = [GlassShareDelegate new];
    delegate.host = host;
    delegate.picker = [[NSSharingServicePicker alloc] initWithItems:@[item]];
    if (!delegate.picker) return false;
    delegate.reply = reply;
    delegate.context = context;
    delegate.picker.delegate = delegate;
    objc_setAssociatedObject(host, &pickerKey, delegate, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    NSRect anchor = glass_share_anchor(host.bounds, host.isFlipped, source);
    [delegate.picker showRelativeToRect:anchor ofView:host preferredEdge:NSMinYEdge];
    return true;
}
