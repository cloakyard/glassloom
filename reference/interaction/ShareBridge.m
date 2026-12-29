// Compile the production bridge with only the picker construction and
// presentation selectors instrumented. AppKit still builds the real picker.
// No window is ordered, no service is invoked and no clipboard is written.
#import <AppKit/AppKit.h>

static id received;
static NSInteger presentations;
static NSView * __weak anchorHost;

@implementation NSSharingServicePicker (GlassloomProbe)
- (instancetype)initWithTestItems:(NSArray *)items {
    NSCAssert(items.count == 1, @"Only the reviewed payload should leave the control");
    received = items.firstObject;
    return [self initWithItems:items];
}
- (void)recordRelativeToRect:(NSRect)rect ofView:(NSView *)view preferredEdge:(NSRectEdge)edge {
    NSCAssert(!view.window.visible && view == anchorHost, @"Unexpected presentation host");
    NSCAssert(NSEqualRects(rect, NSMakeRect(NSMidX(view.bounds), NSMidY(view.bounds), 1, 1))
              && edge == NSMinYEdge, @"Unexpected anchor");
    NSCAssert(self.standardShareMenuItem != nil, @"AppKit rejected the picker");
    presentations++;
}
@end

#define initWithItems initWithTestItems
#define showRelativeToRect recordRelativeToRect
#import "../../crates/glassloom/src/share/mac.m"
#undef showRelativeToRect
#undef initWithItems

typedef struct {
    int responses;
    bool selected;
} Reply;

static void finish(void *context, bool selected) {
    Reply *reply = context;
    reply->responses++;
    reply->selected = selected;
}

static bool openPicker(NSView *host, NSString *value, bool web, Reply *reply) {
    anchorHost = host;
    NSData *bytes = [value dataUsingEncoding:NSUTF8StringEncoding];
    return glass_show_share_picker((__bridge void *)host, bytes.bytes, bytes.length, web, reply, finish);
}

// The Rust item has already passed through the shared canonicalizer when
// this Objective-C boundary receives the bytes.
static NSDictionary *probe(NSView *host, NSString *value, bool web, NSSharingService *choice) {
    Reply reply = {0};
    NSCAssert(openPicker(host, value, web, &reply), @"Picker did not start");
    NSCAssert(!openPicker(host, @"Stale", false, &reply), @"Replaced an active picker");
    GlassShareDelegate *delegate = objc_getAssociatedObject(host, &pickerKey);
    NSCAssert(delegate && delegate.picker.delegate == delegate, @"Lost the completion owner");
    BOOL link = [received isKindOfClass:[NSURL class]];
    NSString *actual = link ? [received absoluteString] : received;
    BOOL exact = [[actual dataUsingEncoding:NSUTF8StringEncoding]
                  isEqual:[value dataUsingEncoding:NSUTF8StringEncoding]];
    NSMutableDictionary *available = [NSMutableDictionary dictionary];
    NSDictionary *names = @{@"mail": NSSharingServiceNameComposeEmail,
                            @"messages": NSSharingServiceNameComposeMessage,
                            @"airDrop": NSSharingServiceNameSendViaAirDrop,
                            @"readingList": NSSharingServiceNameAddToSafariReadingList};
    for (NSString *key in names) {
        NSSharingService *service = [NSSharingService sharingServiceNamed:names[key]];
        available[key] = service ? @([service canPerformWithItems:@[received]]) : NSNull.null;
    }
    [delegate sharingServicePicker:delegate.picker didChooseSharingService:nil];
    NSCAssert(!objc_getAssociatedObject(host, &pickerKey), @"Cancelled picker still owns the host");
    NSCAssert(reply.responses == 1 && !reply.selected, @"Lost cancellation");
    NSCAssert(openPicker(host, value, web, &reply), @"Unable to retry");
    GlassShareDelegate *retry = objc_getAssociatedObject(host, &pickerKey);
    [delegate sharingServicePicker:delegate.picker didChooseSharingService:choice];
    NSCAssert(reply.responses == 1 && objc_getAssociatedObject(host, &pickerKey) == retry,
              @"A stale callback cleared the next picker");
    [retry sharingServicePicker:retry.picker didChooseSharingService:choice];
    [retry sharingServicePicker:retry.picker didChooseSharingService:nil];
    NSCAssert(reply.responses == 2 && reply.selected && !objc_getAssociatedObject(host, &pickerKey),
              @"Expected one accepted handoff");
    return @{@"review":value, @"picker":actual, @"exact":@(exact),
             @"kind":link ? @"URL" : @"text", @"canPerform":available};
}

int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        NSWindow *window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 360, 200)
            styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:YES];
        NSView *host = window.contentView;
        NSSharingService *choice = [[NSSharingService alloc] initWithTitle:@"In-memory selection"
            image:[[NSImage alloc] initWithSize:NSMakeSize(16, 16)] alternateImage:nil
            handler:^{ abort(); }];
        NSData *data = [NSData dataWithContentsOfFile:@"crates/glassloom/tests/share-items.json"];
        NSArray *cases = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
        NSMutableArray *rows = [NSMutableArray array];
        for (NSDictionary *test in cases) {
            if (test[@"value"]) [rows addObject:probe(host, test[@"value"], test[@"url"] != nil, choice)];
        }
        NSCAssert(rows.count >= 7, @"Missing shared fixtures");
        for (NSString *query in @[@"tag[]=a&tag[]=b", @"filter=a|b", @"literal=%", @"encoded=%5B1%5D"]) {
            NSString *url = [@"https://example.invalid/?" stringByAppendingString:query];
            [rows addObject:probe(host, url, true, choice)];
        }
        Reply dropped = {0};
        @autoreleasepool {
            NSView *child = [[NSView alloc] initWithFrame:host.bounds];
            NSCAssert(!openPicker(child, @"Detached", false, &dropped), @"Accepted a detached view");
            [host addSubview:child];
            NSCAssert(openPicker(child, @"Tear down", false, &dropped), @"Missing child picker");
            [child removeFromSuperview];
        }
        NSCAssert(dropped.responses == 1 && !dropped.selected, @"Unowned picker did not cancel once");
        NSCAssert(!window.visible && presentations == (NSInteger)rows.count * 2 + 1, @"Unexpected presentations");
        NSDictionary *report = @{@"items":rows, @"presentations":@(presentations),
                                 @"retries":@(rows.count), @"teardownCancellations":@(dropped.responses)};
        NSData *json = [NSJSONSerialization dataWithJSONObject:report
            options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys | NSJSONWritingWithoutEscapingSlashes error:NULL];
        NSCAssert(json, @"Unable to encode results");
        fwrite(json.bytes, 1, json.length, stdout);
        puts("");
        for (NSDictionary *row in rows) if (![row[@"exact"] boolValue]) return 1;
    }
}
