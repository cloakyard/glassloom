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
    if (!_context) return;
    void *context = _context;
    _context = NULL;
    _reply(context, service != nil);
    NSView *host = _host;
    if (host) objc_setAssociatedObject(host, &pickerKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}
- (void)dealloc {
    if (_context) _reply(_context, false);
}
@end

bool glass_show_share_picker(void *view, const uint8_t *bytes, size_t length, bool web,
                             void *context, GlassShareReply reply) {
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
    NSRect anchor = NSMakeRect(NSMidX(host.bounds), NSMidY(host.bounds), 1, 1);
    [delegate.picker showRelativeToRect:anchor ofView:host preferredEdge:NSMinYEdge];
    return true;
}
