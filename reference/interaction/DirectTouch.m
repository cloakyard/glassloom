// Linked only into replay copies of the public examples. AppKit doesn't
// provide a constructor for hardware NSTouch samples. Stand in for the two
// objects the responder reads, leaving GPUIView and the rest of the app live.
#import <AppKit/AppKit.h>
#import <QuartzCore/CALayer.h>
#include <math.h>
#include <stdint.h>

@interface GLContact : NSObject
@property(nonatomic, strong) NSString *identity;
@property(nonatomic) NSPoint point;
@end

@implementation GLContact
- (NSTouchType)type { return _identity ? NSTouchTypeDirect : NSTouchTypeIndirect; }
- (NSPoint)locationInView:(NSView *)view {
    if (!_identity) abort();
    return NSMakePoint(NSMinX(view.bounds) + _point.x, NSMaxY(view.bounds) - _point.y);
}
@end

@interface GLFrame : NSObject
@property(nonatomic, strong) GLContact *sample;
@property(nonatomic, strong) NSView *view;
@property(nonatomic) NSTouchPhase phase;
@property(nonatomic) NSTimeInterval timestamp;
@end

@implementation GLFrame
- (NSEventModifierFlags)modifierFlags { return 0; }
- (NSSet *)touchesMatchingPhase:(NSTouchPhase)phase inView:(NSView *)view {
    if (phase != _phase || view != _view) abort();
    // An unrelated indirect sample must never join the direct gesture.
    return [NSSet setWithObjects:_sample, [GLContact new], nil];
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

// The runner supplies a compact list of contacts and accessibility actions.
// Read native peers after each frame so a transient wrong value can't be
// concealed by a later rollback or an extra callback.
static NSArray *steps;
static BOOL measureScroll;

static void addPeer(NSMutableDictionary *nodes, NSView *peer) {
    if (!peer.isAccessibilityElement || !peer.accessibilityLabel.length) return;
    // An open menu shares its accessible name with the button that opened it.
    // Its commands now belong to the menu's AX tree, not the host's subviews.
    BOOL menu = [peer.accessibilityRole isEqual:NSAccessibilityMenuRole];
    NSString *key = menu ? [@"AXMenu:" stringByAppendingString:peer.accessibilityLabel]
                         : peer.accessibilityLabel;
    if (nodes[key]) {
        NSLog(@"Duplicate accessibility peer for %@", key);
        abort();
    }
    nodes[key] = peer;
    if (menu) {
        for (NSView *command in peer.accessibilityChildren) addPeer(nodes, command);
    }
}

static NSDictionary<NSString *, NSView *> *peers(NSView *view) {
    NSMutableDictionary *peers = [NSMutableDictionary dictionary];
    for (NSView *child in view.subviews) addPeer(peers, child);
    return peers;
}

static void record(NSView *view) {
    NSDictionary *nodes = peers(view);
    NSMutableDictionary *frame = [NSMutableDictionary dictionary];
    for (NSString *name in nodes) {
        NSView *node = nodes[name];
        NSMutableDictionary *item = [@{@"value": node.accessibilityValue ?: [NSNull null],
                                       @"role": node.accessibilityRole,
                                       @"focused": @(node.isAccessibilityFocused)} mutableCopy];
        if (measureScroll) {
            // Measure pan from the live AX peers, in the contact's coordinate space.
            CGFloat top = view.isFlipped ? NSMinY(node.frame) : NSHeight(view.bounds) - NSMaxY(node.frame);
            item[@"top"] = @(top);
        }
        if ([node.accessibilityRole isEqual:NSAccessibilityOutlineRole]) {
            NSArray *rows = node.accessibilityVisibleRows;
            NSMutableArray *visible = [NSMutableArray array], *selected = [NSMutableArray array];
            CGFloat height = 0;
            for (id row in rows) height = MAX(height, NSHeight([row accessibilityFrame]));
            for (id row in rows) {
                if (NSHeight([row accessibilityFrame]) == height)
                    [visible addObject:[row accessibilityLabel]];
                if ([row isAccessibilitySelected]) [selected addObject:[row accessibilityLabel]];
            }
            item[@"visible"] = visible;
            item[@"selected"] = selected;
            item[@"height"] = @(height);
            for (id column in node.accessibilityColumns) {
                if ([[column accessibilityLabel] isEqual:@"Recording"])
                    item[@"width"] = @(NSWidth([column accessibilityFrame]));
            }
        }
        if ([node.accessibilityRole isEqual:NSAccessibilityCheckBoxRole]) {
            item[@"enabled"] = @(node.isAccessibilityEnabled);
        }
        if ([node.accessibilityRole isEqual:NSAccessibilityRadioGroupRole]) {
            NSMutableArray *choices = [NSMutableArray array];
            for (NSView *choice in node.subviews) {
                if (!choice.isAccessibilityElement) continue;
                [choices addObject:@[choice.accessibilityLabel, @(choice.isAccessibilityEnabled),
                                     choice.accessibilityValue]];
            }
            item[@"choices"] = choices;
        }
        if ([node.accessibilityRole isEqual:NSAccessibilityMenuButtonRole]) {
            item[@"expanded"] = @(node.isAccessibilityExpanded);
        }
        if ([node.accessibilityRole isEqual:NSAccessibilityMenuRole]) {
            item[@"commands"] = [node.accessibilityChildren valueForKey:@"accessibilityLabel"];
        }
        if ([node.accessibilityRole isEqual:NSAccessibilityMenuItemRole]) {
            item[@"height"] = @(NSHeight(node.frame));
            item[@"enabled"] = @(node.isAccessibilityEnabled);
        }
        if ([node.accessibilityRole isEqual:NSAccessibilitySplitterRole]) {
            item[@"size"] = @[@(NSWidth(node.frame)), @(NSHeight(node.frame))];
            item[@"min"] = node.accessibilityMinValue;
            item[@"max"] = node.accessibilityMaxValue;
            item[@"vertical"] = @(node.accessibilityOrientation == NSAccessibilityOrientationVertical);
            item[@"enabled"] = @(node.isAccessibilityEnabled);
        }
        frame[name] = item;
    }
    NSData *data = [NSJSONSerialization dataWithJSONObject:frame options:NSJSONWritingSortedKeys error:nil];
    printf("ax %s\n", [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding].UTF8String);
    fflush(stdout);
}

static void perform(NSView *view, NSArray *step, NSTimeInterval time) {
    NSString *action = step[0];
    if ([action isEqual:@"hold"] || [action isEqual:@"still"]) return;
    if ([action isEqual:@"fling"] || [action isEqual:@"catch"]) {
        // Group both moves and the lift before the next AX snapshot.
        NSInteger y = [step[2] integerValue], dy = [step[3] integerValue];
        perform(view, @[@"down", step[1], @(y)], time - 0.032);
        for (int i = 1; i <= 2; i++) {
            perform(view, @[@"move", step[1], @(y + i*dy)], time - (2-i)*0.016);
        }
        perform(view, @[@"up", step[1], @(y + 2*dy)], time);
        if ([action isEqual:@"catch"]) {
            perform(view, @[@"down", @115, @167], time);
            perform(view, @[@"up", @115, @167], time);
        }
        return;
    }
    if ([action isEqual:@"resize"]) {
        [view.window setContentSize:NSMakeSize([step[1] doubleValue], [step[2] doubleValue])];
        return;
    }
    if ([action hasPrefix:@"ax-"]) {
        NSView *node = peers(view)[step[1]];
        if (!node) {
            NSLog(@"Missing control for %@, present peers %@", step, peers(view).allKeys);
            abort();
        }
        if ([action isEqual:@"ax-set"]) [node setAccessibilityValue:step[2]];
        else if ([action isEqual:@"ax-focus"]) [node setAccessibilityFocused:YES];
        else if ([action isEqual:@"ax-inc"] && [node accessibilityPerformIncrement]) return;
        else if ([action isEqual:@"ax-dec"] && [node accessibilityPerformDecrement]) return;
        else if ([action isEqual:@"ax-press"] && [node accessibilityPerformPress]) return;
        else abort();
        return;
    }
    GLFrame *frame = [GLFrame new];
    frame.timestamp = time;
    frame.view = view;
    frame.sample = [GLContact new];
    // Equal identities in distinct objects exercise the native lifetime rules.
    NSNumber *finger = step.count >= 4 ? step[3] : @1;
    frame.sample.identity = [[NSMutableString alloc] initWithFormat:@"contact-%@", finger];
    frame.sample.point = NSMakePoint([step[1] doubleValue], [step[2] doubleValue]);
    NSEvent *event = (NSEvent *)(id)frame;
    if ([action isEqual:@"down"]) {
        frame.phase = NSTouchPhaseBegan;
        [view touchesBeganWithEvent:event];
    } else if ([action isEqual:@"move"]) {
        frame.phase = NSTouchPhaseMoved;
        [view touchesMovedWithEvent:event];
    } else if ([action isEqual:@"up"]) {
        frame.phase = NSTouchPhaseEnded;
        [view touchesEndedWithEvent:event];
    } else if ([action isEqual:@"cancel"]) {
        frame.phase = NSTouchPhaseCancelled;
        [view touchesCancelledWithEvent:event];
    } else abort();
}

#ifdef GLASSLOOM_CONTROL_PROBE
#import "ControlContact.h"

// The paired control study owns its clock and reads the Rust binding after
// each capture. Use exactly the same AppKit responder path as the AX study.
void GLControlContact(NSString *phase, double x, double y, int finger) {
    NSView *view = findView(NSApp.keyWindow.contentView);
    if (!(view.allowedTouchTypes & NSTouchTypeMaskDirect)) abort();
    perform(view, @[phase, @(x), @(y), @(finger)], NSProcessInfo.processInfo.systemUptime);
}
#else
// A short tap may stay in place or cross a row boundary within the
// eight-point movement threshold. Leave holds, multi-contact sequences
// and explicit timing requests on their own clocks.
static size_t tapLiftIndex(size_t index) {
    if (index + 1 >= steps.count) return SIZE_MAX;
    NSArray *down = steps[index], *next = steps[index + 1];
    if (down.count != 3 || next.count != 3 || ![down[0] isEqual:@"down"]) return SIZE_MAX;
    if (!measureScroll && [next[0] isEqual:@"up"] &&
        [next[1] isEqual:down[1]] && [next[2] isEqual:down[2]]) return index + 1;
    if (index + 2 >= steps.count || ![next[0] isEqual:@"move"]) return SIZE_MAX;
    NSArray *up = steps[index + 2];
    if (up.count != 3 || ![up[0] isEqual:@"up"] ||
        ![up[1] isEqual:next[1]] || ![up[2] isEqual:next[2]]) return SIZE_MAX;
    return hypot([next[1] doubleValue] - [down[1] doubleValue],
                 [next[2] doubleValue] - [down[2] doubleValue]) <= 8 ? index + 2 : SIZE_MAX;
}

static void advance(size_t index) {
    static size_t tapDown, tapLift = SIZE_MAX;
    static NSTimeInterval tapStart;
    static NSTimeInterval lastInput;
    static NSTimeInterval holdStart;
    static size_t holdDown = SIZE_MAX;
    NSView *view = findView(NSApp.keyWindow.contentView);
    if (!view && !index) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 4),
                       dispatch_get_main_queue(), ^{ advance(0); });
        return;
    }
    if (!(view.allowedTouchTypes & NSTouchTypeMaskDirect)) abort();
    if (measureScroll && index) {
        printf("elapsed %.3f\n", (NSProcessInfo.processInfo.systemUptime - lastInput) * 1000);
    }
    // A contact can publish a callback before the display link paints
    // the matching AX peers, especially on a busy runner. Flush one
    // AppKit layer update between gestures. Keep direct taps in one
    // input turn. A synchronous drawable wait between down and up can
    // itself cross the hold threshold. Still query every live peer and
    // check every callback, then flush the committed state after lift.
    BOOL startingHold = holdDown != SIZE_MAX && index == holdDown + 1;
    if (index && !measureScroll && tapLift == SIZE_MAX && !startingHold) {
        [view.layer setNeedsDisplay];
        [view.layer displayIfNeeded];
    }
    record(view);
    if (holdDown != SIZE_MAX) {
        double elapsed = (NSProcessInfo.processInfo.systemUptime - holdStart) * 1000;
        printf("hold %zu %s %.3f ms\n", holdDown, startingHold ? "down" : "held", elapsed);
        if (!startingHold) holdDown = SIZE_MAX;
    }
    if (index == steps.count) {
        puts("replay complete");
        exit(0);
    }
    printf("sample %zu\n", index);
    fflush(stdout);
    NSTimeInterval now = NSProcessInfo.processInfo.systemUptime;
    lastInput = now;
    if (tapLift == SIZE_MAX) {
        tapLift = tapLiftIndex(index);
        tapDown = index;
        tapStart = now;
    } else if (index == tapLift) {
        printf("%s tap %zu duration %.3f ms\n", tapLift == tapDown + 1 ? "stationary" : "drifting",
               tapDown, (now - tapStart) * 1000);
        fflush(stdout);
        if (now - tapStart >= 0.5) {
            NSLog(@"%@ tap %zu reached the long-press deadline at %.3f ms before lift",
                  tapLift == tapDown + 1 ? @"Stationary" : @"Drifting", tapDown,
                  (now - tapStart) * 1000);
            exit(1);
        }
        tapLift = SIZE_MAX;
    }
    perform(view, steps[index], now);
    NSString *action = steps[index][0];
    // Sample the initial contact before yielding to a drawable wait or
    // long-press timer. Preserve the original 200 + 600 ms before
    // the settled AX read so the revealed menu has time to paint its items.
    if (!measureScroll && [action isEqual:@"down"] && index + 1 < steps.count &&
        [steps[index + 1][0] isEqual:@"hold"]) {
        holdDown = index;
        holdStart = now;
        advance(index + 1);
        return;
    }
    int64_t delay = [action isEqual:@"hold"] || [action isEqual:@"still"] ? 600 : 200;
    if (startingHold) delay += 200;
    if ([action isEqual:@"fling"]) delay = 1400;
    // A fifth field requests a timed AX reading before the next event.
    if (measureScroll && [steps[index] count] == 5) delay = [steps[index][4] longLongValue];
    if (tapLift != SIZE_MAX) {
        // Even one dispatch_after can let the long-press timer win on a
        // busy runner. Keep the tap in one turn, with every AX reading
        // and the real elapsed-time check before lift.
        advance(index + 1);
        return;
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, delay * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{ advance(index + 1); });
}

__attribute__((constructor)) static void installReplay(void) {
    if (!getenv("GLASSLOOM_APPKIT_REPLAY")) return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC),
                   dispatch_get_main_queue(), ^{
        NSString *sequence = NSProcessInfo.processInfo.environment[@"GLASSLOOM_APPKIT_REPLAY"];
        NSArray *arguments = NSProcessInfo.processInfo.arguments;
        measureScroll = [arguments containsObject:@"--scroll-stepper"] ||
                        [arguments containsObject:@"--scroll-controls"];
        steps = [NSJSONSerialization JSONObjectWithData:[sequence dataUsingEncoding:NSUTF8StringEncoding]
                                              options:0 error:nil];
        if (!steps.count) abort();
        advance(0);
    });
}
#endif
