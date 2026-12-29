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
    return glass_show_share_picker((__bridge void *)host, bytes.bytes, bytes.length, web, NULL, reply, finish);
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

// Complete while another window has its own active picker. Simulate a
// consumer immediately asking for the next item from the completion.
typedef struct {
    NSView * __unsafe_unretained host;
    Reply first, next;
    bool released, restarted;
} Retry;

static void restart(void *context, bool selected) {
    Retry *state = context;
    finish(&state->first, selected);
    state->released = objc_getAssociatedObject(state->host, &pickerKey) == nil;
    state->restarted = openPicker(state->host, @"Next", false, &state->next);
}

static NSDictionary *lifecycle(NSView *host, NSSharingService *choice, bool selected) {
    NSInteger start = presentations;
    Retry state = {.host = host};
    Reply dropped = {0};
    anchorHost = host;
    const uint8_t bytes[] = "First";
    NSCAssert(glass_show_share_picker((__bridge void *)host, bytes, sizeof(bytes) - 1,
                                      false, NULL, &state, restart), @"First host unavailable");
    GlassShareDelegate *first = objc_getAssociatedObject(host, &pickerKey);
    BOOL otherPreserved = NO;
    @autoreleasepool {
        NSWindow *second = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 240, 120)
            styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:YES];
        NSView *child = [[NSView alloc] initWithFrame:second.contentView.bounds];
        [second.contentView addSubview:child];
        NSCAssert(openPicker(child, @"Second", false, &dropped), @"Unrelated host was blocked");
        NSSharingServicePicker *other = [objc_getAssociatedObject(child, &pickerKey) picker];
        NSCAssert(other && other != first.picker, @"Hosts shared a picker");
        NSCAssert(!openPicker(child, @"Busy", false, &dropped), @"Replaced second picker");
        [first sharingServicePicker:first.picker didChooseSharingService:selected ? choice : nil];
        [first sharingServicePicker:first.picker didChooseSharingService:selected ? nil : choice];
        otherPreserved = dropped.responses == 0 && [objc_getAssociatedObject(child, &pickerKey) picker] == other;
        [child removeFromSuperview];
    }
    GlassShareDelegate *next = objc_getAssociatedObject(host, &pickerKey);
    BOOL survived = next && next != first && next.picker.delegate == next && !state.next.responses;
    [next sharingServicePicker:next.picker didChooseSharingService:selected ? nil : choice];
    [next sharingServicePicker:next.picker didChooseSharingService:selected ? choice : nil];
    NSCAssert(!objc_getAssociatedObject(host, &pickerKey), @"Last picker orphaned");
    return @{@"presentations":@(presentations-start), @"firstCount":@(state.first.responses),
             @"firstSelected":@(state.first.selected), @"releasedAtReply":@(state.released),
             @"retryOpened":@(state.restarted), @"retrySurvived":@(survived),
             @"retryCount":@(state.next.responses), @"retrySelected":@(state.next.selected),
             @"otherPreserved":@(otherPreserved), @"otherCount":@(dropped.responses),
             @"otherSelected":@(dropped.selected)};
}

static NSDictionary *lifecycleReport(NSView *host, NSSharingService *choice) {
    NSDictionary *cancel = lifecycle(host, choice, false);
    NSDictionary *select = lifecycle(host, choice, true);
    // Report a selection from a different picker, followed by a real
    // cancellation from the original one. The latter must be authoritative.
    Reply reply = {0};
    NSCAssert(openPicker(host, @"Owner", false, &reply), @"Owner unavailable");
    GlassShareDelegate *owner = objc_getAssociatedObject(host, &pickerKey);
    NSSharingServicePicker *foreign = [[NSSharingServicePicker alloc] initWithItems:@[@"Foreign"]];
    [owner sharingServicePicker:foreign didChooseSharingService:choice];
    BOOL ignored = !reply.responses && objc_getAssociatedObject(host, &pickerKey) == owner;
    [owner sharingServicePicker:owner.picker didChooseSharingService:nil];
    return @{@"cancel":cancel, @"selection":select, @"foreignIgnored":@(ignored),
             @"ownerCount":@(reply.responses), @"ownerSelected":@(reply.selected)};
}

static void encode(NSDictionary *report) {
    NSData *json = [NSJSONSerialization dataWithJSONObject:report
        options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys | NSJSONWritingWithoutEscapingSlashes error:NULL];
    NSCAssert(json, @"Unable to encode results");
    fwrite(json.bytes, 1, json.length, stdout);
    puts("");
}

static void verifyAnchors(void) {
    NSRect host = NSMakeRect(10, 20, 640, 480);
    NSRect center = NSMakeRect(330, 260, 1, 1);
    double face[] = {549, 24, 63, 28};
    double clipped[] = {-5, 470, 44, 44};
    double outside[] = {650, 20, 44, 44};
    double empty[] = {52, 70, 0, 28};
    double invalid[] = {NAN, 20, 44, 44};
    NSCAssert(NSEqualRects(glass_share_anchor(host, YES, face), NSMakeRect(559, 44, 63, 28)), @"Flipped");
    NSCAssert(NSEqualRects(glass_share_anchor(host, NO, face), NSMakeRect(559, 448, 63, 28)), @"Bottom up");
    NSCAssert(NSEqualRects(glass_share_anchor(host, YES, clipped), NSMakeRect(10, 490, 39, 10)), @"Clip");
    NSCAssert(NSEqualRects(glass_share_anchor(host, NO, clipped), NSMakeRect(10, 20, 39, 10)), @"Reverse clip");
    for (int flipped = 0; flipped <= 1; flipped++) {
        NSCAssert(NSEqualRects(glass_share_anchor(host, flipped, NULL), center), @"Programmatic");
        NSCAssert(NSEqualRects(glass_share_anchor(host, flipped, outside), center), @"Offscreen");
        NSCAssert(NSEqualRects(glass_share_anchor(host, flipped, empty), center), @"Empty");
        NSCAssert(NSEqualRects(glass_share_anchor(host, flipped, invalid), center), @"Nonfinite");
    }
}

int main(int argc, const char **argv) {
    verifyAnchors();
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        NSWindow *window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 360, 200)
            styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:YES];
        NSView *host = window.contentView;
        NSSharingService *choice = [[NSSharingService alloc] initWithTitle:@"In-memory selection"
            image:[[NSImage alloc] initWithSize:NSMakeSize(16, 16)] alternateImage:nil
            handler:^{ abort(); }];
        if (argc == 2 && strcmp(argv[1], "--lifecycle") == 0) {
            encode(lifecycleReport(host, choice));
            NSCAssert(!window.visible, @"Probe showed a window");
            return 0;
        }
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
        encode(report);
        for (NSDictionary *row in rows) if (![row[@"exact"] boolValue]) return 1;
    }
}
