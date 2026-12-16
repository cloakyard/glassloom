// Linked only into the replay copy of the ranges example. AppKit doesn't
// provide a constructor for hardware NSTouch samples. Stand in for the two
// objects the responder reads, leaving GPUIView and the rest of the app live.
#import <AppKit/AppKit.h>

@interface GLContact : NSObject
@property(nonatomic, strong) NSString *identity;
@property(nonatomic) NSPoint point;
@end

@implementation GLContact
- (NSTouchType)type { return NSTouchTypeDirect; }
- (NSPoint)locationInView:(NSView *)view {
    return NSMakePoint(NSMinX(view.bounds) + _point.x, NSMaxY(view.bounds) - _point.y);
}
@end

@interface GLFrame : NSObject
@property(nonatomic, strong) GLContact *sample;
@property(nonatomic, strong) NSView *view;
@property(nonatomic) NSTouchPhase phase;
@end

@implementation GLFrame
- (NSEventModifierFlags)modifierFlags { return 0; }
- (NSSet *)touchesMatchingPhase:(NSTouchPhase)phase inView:(NSView *)view {
    if (phase != _phase || view != _view) abort();
    return [NSSet setWithObject:_sample];
}
@end

static NSView *findView(NSView *root) {
    if ([root isKindOfClass:NSClassFromString(@"GPUIView")]) return root;
    for (NSView *child in root.subviews) {
        NSView *match = findView(child);
        if (match) return match;
    }
    return nil;
}

static const struct {
    NSTouchPhase phase;
    int finger;
    int x, y;
} steps[] = {
    // A vertical pan and a cancelled tap must leave the model untouched.
    {NSTouchPhaseBegan, 1, 105, 77},
    {NSTouchPhaseMoved, 1, 105, 25},
    {NSTouchPhaseEnded, 1, 105, 25},
    {NSTouchPhaseBegan, 1, 350, 70},
    {NSTouchPhaseCancelled, 1, 350, 70},
    // Discard a live preview, first on cancellation and then on a second touch.
    {NSTouchPhaseBegan, 1, 180, 77},
    {NSTouchPhaseMoved, 1, 255, 77},
    {NSTouchPhaseCancelled, 1, 255, 77},
    {NSTouchPhaseBegan, 1, 180, 77},
    {NSTouchPhaseMoved, 1, 105, 77},
    {NSTouchPhaseBegan, 2, 350, 70},
    {NSTouchPhaseEnded, 1, 105, 77},
    {NSTouchPhaseEnded, 2, 350, 70},
    // Reuse the identities. Commit once, then step once.
    {NSTouchPhaseBegan, 1, 180, 77},
    {NSTouchPhaseMoved, 1, 105, 77},
    {NSTouchPhaseEnded, 1, 105, 77},
    {NSTouchPhaseBegan, 2, 350, 70},
    {NSTouchPhaseEnded, 2, 350, 70},
};

static void advance(size_t index) {
    NSView *view = findView(NSApp.keyWindow.contentView);
    if (!view && !index) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 4),
                       dispatch_get_main_queue(), ^{ advance(0); });
        return;
    }
    if (!(view.allowedTouchTypes & NSTouchTypeMaskDirect)) abort();
    if (index == sizeof(steps) / sizeof(*steps)) {
        puts("replay complete");
        exit(0);
    }
    GLFrame *frame = [GLFrame new];
    frame.phase = steps[index].phase;
    frame.view = view;
    frame.sample = [GLContact new];
    // Equal identities in distinct objects exercise the native lifetime rules.
    frame.sample.identity = [[NSMutableString alloc] initWithFormat:@"contact-%d", steps[index].finger];
    frame.sample.point = NSMakePoint(steps[index].x, steps[index].y);
    NSEvent *event = (NSEvent *)(id)frame;
    printf("sample %zu\n", index);
    fflush(stdout);
    switch (frame.phase) {
        case NSTouchPhaseBegan: [view touchesBeganWithEvent:event]; break;
        case NSTouchPhaseMoved: [view touchesMovedWithEvent:event]; break;
        case NSTouchPhaseEnded: [view touchesEndedWithEvent:event]; break;
        case NSTouchPhaseCancelled: [view touchesCancelledWithEvent:event]; break;
        default: abort();
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 8),
                   dispatch_get_main_queue(), ^{ advance(index + 1); });
}

__attribute__((constructor)) static void installReplay(void) {
    if (!getenv("GLASSLOOM_APPKIT_REPLAY")) return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC),
                   dispatch_get_main_queue(), ^{ advance(0); });
}
