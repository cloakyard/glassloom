#import <AppKit/AppKit.h>
#import <QuartzCore/CAMetalLayer.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#include <stdio.h>
#include <unistd.h>

// The reference specimen always belongs to the GPUI fixture window.
extern void *probe_make_swiftui(uint8_t strength);
extern int32_t probe_swiftui_contrast(void);
extern int32_t probe_swiftui_reduced_transparency(void);
static NSView *specimen;
static int specimenKind;
static uint8_t specimenStrength;
static NSTask *focusPeer;
static NSFileHandle *focusCommands;
static bool recordContrast;

bool probe_reduce_transparency(void) {
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceTransparency;
}

bool probe_reduce_motion(void) {
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
}

bool probe_check_contrast(bool increased) {
    recordContrast = true;
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldIncreaseContrast == increased;
}

// A second process with an independent AppKit event loop, owned by the probe.
// Closing the command pipe also closes the helper if the probe exits early.
void probe_run_focus_peer(void) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        NSRunningApplication *parent = [NSRunningApplication runningApplicationWithProcessIdentifier:getppid()];
        NSRect screen = NSScreen.mainScreen.visibleFrame;
        NSWindow *window = [[NSWindow alloc] initWithContentRect:NSMakeRect(NSMinX(screen)+8, NSMinY(screen)+8, 180, 36)
            styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
        window.title = @"Glass focus companion";
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            int command;
            while ((command = getchar()) != EOF) {
                int request = command;
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (@available(macOS 14.0, *)) {
                        if (request == 'b') {
                            [window makeKeyAndOrderFront:nil];
                            [NSRunningApplication.currentApplication activateFromApplication:parent options:0];
                        } else if (request == 'f') {
                            [app yieldActivationToApplication:parent];
                            [parent activateFromApplication:NSRunningApplication.currentApplication options:0];
                        }
                    }
                });
            }
            dispatch_async(dispatch_get_main_queue(), ^{ [app terminate:nil]; });
        });
        [app run];
    }
}

bool probe_start_focus_peer(void) {
    focusPeer = [NSTask new];
    focusPeer.executableURL = NSBundle.mainBundle.executableURL;
    focusPeer.arguments = @[@"--focus-peer"];
    NSPipe *pipe = [NSPipe pipe];
    focusPeer.standardInput = pipe;
    NSError *error = nil;
    if (![focusPeer launchAndReturnError:&error]) {
        NSLog(@"Could not start focus companion: %@", error);
        return false;
    }
    focusCommands = pipe.fileHandleForWriting;
    return true;
}

void probe_set_application_focus(bool foreground) {
    if (@available(macOS 14.0, *)) {
        if (!foreground) {
            NSRunningApplication *peer = [NSRunningApplication runningApplicationWithProcessIdentifier:focusPeer.processIdentifier];
            if (peer) [NSApp yieldActivationToApplication:peer];
        }
        char command = foreground ? 'f' : 'b';
        [focusCommands writeData:[NSData dataWithBytes:&command length:1]];
    }
}

void probe_set_capture_appearance(void *view, bool dark) {
    NSView *host = (__bridge NSView *)view;
    // Let GPUI release its window update before AppKit synchronously notifies the view.
    dispatch_async(dispatch_get_main_queue(), ^{
        host.window.appearance = [NSAppearance appearanceNamed:dark ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
    });
}

// Change the real key/main window inside this process, without changing desktop settings.
void probe_set_capture_key(void *view, bool key) {
    NSWindow *fixture = [(__bridge NSView *)view window];
    dispatch_async(dispatch_get_main_queue(), ^{
        static NSWindow *companion;
        if (key) {
            [fixture makeKeyAndOrderFront:nil];
            [companion orderOut:nil];
            return;
        }
        if (!companion) {
            NSRect frame = NSMakeRect(NSMinX(fixture.screen.visibleFrame) + 8,
                                      NSMinY(fixture.screen.visibleFrame) + 8, 160, 36);
            companion = [[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled
                                         backing:NSBackingStoreBuffered defer:NO];
            companion.title = @"Glass focus fixture";
        }
        [companion makeKeyAndOrderFront:nil];
    });
}

bool probe_has_appkit_glass(void) {
    if (@available(macOS 26.0, *)) return true;
    return false;
}

void probe_native_glass(void *view, int kind, uint8_t strength, double x, double y, double w, double h) {
    if (@available(macOS 26.0, *)) {
        NSView *host = (__bridge NSView *)view;
        if (kind != specimenKind || strength != specimenStrength) {
            [specimen removeFromSuperview];
            specimen = nil;
            specimenKind = kind;
            specimenStrength = strength;
        }
        if (kind == 0) return;
        if (!specimen && kind == 1) {
            NSGlassEffectView *glass = [NSGlassEffectView new];
            glass.style = strength == 50 ? NSGlassEffectViewStyleRegular : NSGlassEffectViewStyleClear;
            NSView *content = [NSView new];
            NSTextField *label = [NSTextField labelWithString:@"Soundings"];
            label.font = [NSFont systemFontOfSize:20 weight:NSFontWeightSemibold];
            label.translatesAutoresizingMaskIntoConstraints = NO;
            [content addSubview:label];
            [NSLayoutConstraint activateConstraints:@[
                [label.centerXAnchor constraintEqualToAnchor:content.centerXAnchor],
                [label.centerYAnchor constraintEqualToAnchor:content.centerYAnchor],
            ]];
            glass.contentView = content;
            glass.cornerRadius = h / 2;
            specimen = glass;
        } else if (!specimen && kind == 2) {
            specimen = CFBridgingRelease(probe_make_swiftui(strength));
        }
        if (specimen.superview != host) [host addSubview:specimen];
        specimen.frame = NSMakeRect(x, host.isFlipped ? y : NSHeight(host.bounds) - y - h, w, h);
    }
}

// Exercise pointer handling in this probe's own event queue during capture checks.
void probe_strength_pointer(void *view, uint8_t phase, double x, double y, uint8_t clicks) {
    NSView *host = (__bridge NSView *)view;
    NSWindow *window = host.window;
    NSPoint point = NSMakePoint(x, NSHeight(window.contentView.bounds) - y);
    // mouseEventWithType can report buttonNumber 0 even for a synthetic
    // rightMouseDown. GPUI reads the number, so supply the actual right button.
    if (phase == 3 || phase == 4) {
        CGPoint screen = CGPointMake(x, NSMaxY(NSScreen.screens.firstObject.frame) - point.y);
        CGEventRef click = CGEventCreateMouseEvent(NULL, phase == 3 ? kCGEventRightMouseDown : kCGEventRightMouseUp,
                                                   screen, kCGMouseButtonRight);
        if (!click) return;
        CGEventSetFlags(click, 0);
        CGEventSetIntegerValueField(click, kCGMouseEventClickState, clicks);
        NSEvent *event = [NSEvent eventWithCGEvent:click];
        CFRelease(click);
        if (!window.isKeyWindow || event.buttonNumber != 1 || !NSEqualPoints(event.locationInWindow, point)) return;
        dispatch_async(dispatch_get_main_queue(), ^{
            if (phase == 3) [host rightMouseDown:event];
            else [host rightMouseUp:event];
        });
        return;
    }
    NSEventType types[] = {NSEventTypeLeftMouseDown, NSEventTypeLeftMouseDragged, NSEventTypeLeftMouseUp};
    if (phase >= 3) return;
    NSEvent *event = [NSEvent mouseEventWithType:types[phase] location:point modifierFlags:0
        timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:window.windowNumber
        context:nil eventNumber:0 clickCount:clicks pressure:phase == 2 ? 0 : 1];
    [NSApp postEvent:event atStart:NO];
}

// Deliver only to the fixture's GPUI view, outside its current update.
bool probe_collection_wheel(void *view, double x, double y, int32_t dx, int32_t dy) {
    NSView *host = (__bridge NSView *)view;
    if (!host.window.isKeyWindow) return false;
    NSPoint point = NSMakePoint(x, NSHeight(host.window.contentView.bounds) - y);
    CGEventRef wheel = CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitPixel, 2, dy, dx);
    if (!wheel) return false;
    CGEventSetLocation(wheel, CGPointMake(x, NSMaxY(NSScreen.screens.firstObject.frame) - point.y));
    NSEvent *event = [NSEvent eventWithCGEvent:wheel];
    CFRelease(wheel);
    if (!event.hasPreciseScrollingDeltas || !NSEqualPoints(event.locationInWindow, point) ||
        event.scrollingDeltaX != dx || event.scrollingDeltaY != dy) return false;
    dispatch_async(dispatch_get_main_queue(), ^{ [host scrollWheel:event]; });
    return true;
}

// Request a distinct backing surface from the actual GPUI view. The old layer
// stays alive here only long enough to verify that the drawable pool changed.
static unsigned surfaceGeneration;
bool probe_replace_surface(void *view) {
    NSView *host = (__bridge NSView *)view;
    CAMetalLayer *old = (CAMetalLayer *)host.layer;
    if (![old isKindOfClass:CAMetalLayer.class]) return false;
    CAMetalLayer *fresh = (CAMetalLayer *)[host makeBackingLayer];
    if (![fresh isKindOfClass:CAMetalLayer.class] || fresh == old) return false;
    host.layer = fresh;
    [host setNeedsDisplay:YES];
    if (host.layer != fresh || old.superlayer || fresh.device != old.device ||
        fresh.contentsScale != old.contentsScale || fresh.framebufferOnly ||
        fresh.opaque != old.opaque ||
        fresh.maximumDrawableCount != old.maximumDrawableCount ||
        !CGSizeEqualToSize(fresh.drawableSize, old.drawableSize)) return false;
    ++surfaceGeneration;
    return true;
}

// Capture this process's own window by ID. This also captures AppKit's compositor pass.
typedef void (*CaptureFinished)(void *, bool);
void probe_capture(void *view, const char *path, bool dark, void *context, CaptureFinished finished) {
    NSWindow *window = [(__bridge NSView *)view window];
    CGWindowID windowID = (CGWindowID)window.windowNumber;
    CGFloat scale = window.backingScaleFactor;
    NSString *filename = [NSString stringWithUTF8String:path];
    NSString *record = [[filename stringByDeletingLastPathComponent] stringByAppendingPathComponent:@"conditions.json"];
    NSMutableDictionary *records = [NSMutableDictionary dictionary];
    NSData *existing = [NSData dataWithContentsOfFile:record];
    if (existing) [records addEntriesFromDictionary:[NSJSONSerialization JSONObjectWithData:existing options:0 error:NULL]];
    NSWorkspace *workspace = NSWorkspace.sharedWorkspace;
    NSMutableDictionary *conditions = [@{
        @"os": NSProcessInfo.processInfo.operatingSystemVersionString, @"scale": @(scale),
        @"appearance": window.effectiveAppearance.name, @"keyWindow": @(window.isKeyWindow),
        @"mainWindow": @(window.isMainWindow), @"applicationActive": @(NSApp.isActive),
        @"reduceTransparency": @(workspace.accessibilityDisplayShouldReduceTransparency),
        @"increaseContrast": @(workspace.accessibilityDisplayShouldIncreaseContrast),
        @"reduceMotion": @(workspace.accessibilityDisplayShouldReduceMotion)
    } mutableCopy];
    if (focusPeer) {
        pid_t pid = workspace.frontmostApplication.processIdentifier;
        conditions[@"foregroundOwner"] = pid == NSProcessInfo.processInfo.processIdentifier ? @"probe" :
                                        pid == focusPeer.processIdentifier ? @"companion" : @"other";
    }
    if (getenv("GLASSLOOM_PREFERENCE_STUDY") && specimenKind == 2) {
        conditions[@"swiftuiReduceTransparency"] = @(probe_swiftui_reduced_transparency());
    }
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--capture-recovery"]) {
        NSView *host = (__bridge NSView *)view;
        CAMetalLayer *layer = (CAMetalLayer *)host.layer;
        NSView *content = window.contentView;
        NSUInteger count = 0, active = 0;
        // A clear layer alone cannot tell a blurred window from plain
        // transparency. Check the effect view in the actual stacking order.
        BOOL belowHost = YES;
        for (NSView *child in content.subviews) {
            if (child == host) belowHost = NO;
            if (![child isKindOfClass:NSVisualEffectView.class]) continue;
            NSVisualEffectView *effect = (NSVisualEffectView *)child;
            ++count;
            if (belowHost && !effect.hiddenOrHasHiddenAncestor &&
                effect.state == NSVisualEffectStateActive &&
                effect.blendingMode == NSVisualEffectBlendingModeBehindWindow &&
                NSEqualRects(effect.frame, content.bounds)) ++active;
        }
        conditions[@"windowOpaque"] = @(window.opaque);
        conditions[@"layerOpaque"] = @(layer.opaque);
        conditions[@"effectViews"] = @(count);
        conditions[@"activeBackdrops"] = @(belowHost ? 0 : active);
        conditions[@"surfaceGeneration"] = @(surfaceGeneration);
        conditions[@"drawableWidth"] = @(layer.drawableSize.width);
        conditions[@"drawableHeight"] = @(layer.drawableSize.height);
        conditions[@"drawableCount"] = @(layer.maximumDrawableCount);
    }
    if (recordContrast) {
        conditions[@"gpuiColorScheme"] = dark ? @"dark" : @"light";
        if (specimenKind == 2) {
            int32_t value = probe_swiftui_contrast();
            conditions[@"swiftuiContrast"] = value < 0 ? @"unobserved" : value ? @"increased" : @"standard";
        }
    }
    records[filename.lastPathComponent] = conditions;
    NSData *json = [NSJSONSerialization dataWithJSONObject:records options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:NULL];
    if (![json writeToFile:record atomically:YES]) { finished(context, false); return; }
    if (@available(macOS 14.4, *)) {
        [SCShareableContent getCurrentProcessShareableContentWithCompletionHandler:^(SCShareableContent *content, NSError *error) {
            for (SCWindow *candidate in content.windows) {
                if (candidate.windowID != windowID) continue;
                SCContentFilter *filter = [[SCContentFilter alloc] initWithDesktopIndependentWindow:candidate];
                SCStreamConfiguration *config = [SCStreamConfiguration new];
                config.width = lround(candidate.frame.size.width * scale);
                config.height = lround(candidate.frame.size.height * scale);
                config.showsCursor = NO;
                config.ignoreShadowsSingleWindow = YES;
                [SCScreenshotManager captureImageWithFilter:filter configuration:config completionHandler:^(CGImageRef image, NSError *captureError) {
                    if (!image) {
                        NSLog(@"Window capture failed: %@", captureError);
                        finished(context, false);
                        return;
                    }
                    NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithCGImage:image];
                    NSData *png = [bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
                    finished(context, [png writeToFile:filename atomically:YES]);
                }];
                return;
            }
            NSLog(@"Could not find the probe window: %@", error);
            finished(context, false);
        }];
    } else {
        finished(context, false);
    }
}

// Run after GPUI releases its current App borrow. AppKit validates each
// menu item by calling back into GPUI on the main thread.
void probe_notebook_menu(const char *file, const char *command) {
    NSString *path = [NSString stringWithUTF8String:file];
    NSString *target = [NSString stringWithUTF8String:command];
    dispatch_async(dispatch_get_main_queue(), ^{
        NSMutableDictionary *groups = [NSMutableDictionary dictionary];
        NSMenuItem *chosen = nil;
        for (NSMenuItem *root in NSApp.mainMenu.itemArray) {
            if (![@[@"File", @"Edit", @"View", @"Notebook"] containsObject:root.title]) continue;
            NSMenu *menu = root.submenu;
            [menu update];
            NSMutableArray *items = [NSMutableArray array];
            for (NSMenuItem *item in menu.itemArray) {
                if (item.isSeparatorItem) continue;
                [items addObject:@{@"title": item.title, @"enabled": @(item.isEnabled),
                    @"key": item.keyEquivalent, @"flags": @(item.keyEquivalentModifierMask)}];
                if ([item.title isEqualToString:target]) chosen = item;
            }
            groups[root.title] = items;
        }
        NSData *data = [NSJSONSerialization dataWithJSONObject:groups
            options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:nil];
        [data writeToFile:path atomically:YES];
        if (chosen.isEnabled) [chosen.menu performActionForItemAtIndex:[chosen.menu indexOfItem:chosen]];
    });
}
