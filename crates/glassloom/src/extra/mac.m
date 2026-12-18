#import <AppKit/AppKit.h>

typedef void (*GlassStatusPress)(const void *);

@interface GlassStatusTarget : NSObject
@property(nonatomic, strong) NSStatusItem *item;
@property(nonatomic) const void *context;
@property(nonatomic) GlassStatusPress press;
@end

@implementation GlassStatusTarget
- (void)activate:(id)sender {
    if (_context) _press(_context);
}
@end

void *glass_status_create(const uint8_t *bytes, size_t length, const void *context, GlassStatusPress press) {
    GlassStatusTarget *target = [GlassStatusTarget new];
    target.item = [NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
    NSStatusBarButton *button = target.item.button;
    if (!button) {
        if (target.item) [NSStatusBar.systemStatusBar removeStatusItem:target.item];
        return NULL;
    }
    target.context = context;
    target.press = press;
    button.title = [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding];
    button.target = target;
    button.action = @selector(activate:);
    [button sendActionOn:NSEventMaskLeftMouseUp | NSEventMaskRightMouseUp];
    return (__bridge_retained void *)target;
}

void glass_status_remove(void *handle) {
    GlassStatusTarget *target = (__bridge_transfer GlassStatusTarget *)handle;
    target.context = NULL;
    target.item.button.target = nil;
    target.item.button.action = NULL;
    [NSStatusBar.systemStatusBar removeStatusItem:target.item];
}
