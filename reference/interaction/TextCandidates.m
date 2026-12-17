// Optional, linked only into the input method study. Unlike TextInput.m this
// drives Apple's input method with key events and observes the WindowServer.
#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>
#import <libproc.h>

static NSString *const pinyin = @"com.apple.inputmethod.SCIM.ITABC";
static TISInputSourceRef previous;
static NSMutableArray *enabled;
static NSMutableArray *samples;
static NSView *field;
static NSString *original;
static NSDictionary *before;
static NSMutableDictionary *sample;
static pid_t target;

static NSString *identifier(TISInputSourceRef source) {
    return source ? (__bridge NSString *)TISGetInputSourceProperty(source, kTISPropertyInputSourceID) : nil;
}

static NSString *currentSource(void) {
    TISInputSourceRef current = TISCopyCurrentKeyboardInputSource();
    NSString *name = identifier(current);
    if (current) CFRelease(current);
    return name;
}

static void finish(NSString *status, NSString *reason) {
    if (previous) {
        OSStatus restored = TISSelectInputSource(previous);
        if (restored || ![currentSource() isEqual:identifier(previous)]) {
            status = @"failed";
            reason = @"Could not restore the original input source";
        } else {
            for (id temporary in enabled.reverseObjectEnumerator) {
                if (TISDisableInputSource((__bridge TISInputSourceRef)temporary)) {
                    status = @"failed";
                    reason = @"Could not disable the temporary source";
                }
            }
        }
    }
    NSDictionary *result = @{@"source":pinyin, @"status":status, @"reason":reason, @"samples":samples};
    NSData *data = [NSJSONSerialization dataWithJSONObject:result options:0 error:nil];
    printf("panels %s\n", [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding].UTF8String);
    fflush(stdout);
    exit([status isEqual:@"failed"] ? 1 : 0);
}

static NSArray *installed(NSDictionary *filter) {
    return CFBridgingRelease(TISCreateInputSourceList((__bridge CFDictionaryRef)filter, true));
}

static void enableIfNeeded(TISInputSourceRef source) {
    if (CFBooleanGetValue(TISGetInputSourceProperty(source, kTISPropertyInputSourceIsEnabled))) return;
    OSStatus status = TISEnableInputSource(source);
    if (status) finish(@"unavailable", [NSString stringWithFormat:@"Enable %@ failed (%d)",
                                       identifier(source), (int)status]);
    [enabled addObject:(__bridge id)source];
    NSLog(@"Temporarily enabled %@", identifier(source));
}

static void activateSource(void) {
    if ([currentSource() isEqual:pinyin]) return;
    // A local run only uses an already selected source. Only an ephemeral
    // GitHub-hosted Mac may temporarily enable the bundled Pinyin mode.
    if (![NSProcessInfo.processInfo.environment[@"GLASSLOOM_RUNNER_ENVIRONMENT"] isEqual:@"github-hosted"])
        finish(@"unavailable", @"Select Pinyin - Simplified before this local study");
    NSDictionary *filter = @{(__bridge NSString *)kTISPropertyInputSourceID:pinyin};
    NSArray *modes = installed(filter);
    if (!modes.count) finish(@"unavailable", @"Apple Pinyin mode is not installed");
    previous = TISCopyCurrentKeyboardInputSource();
    if (!previous) finish(@"unavailable", @"Missing original input source");
    enabled = [NSMutableArray array];
    TISInputSourceRef mode = (__bridge TISInputSourceRef)modes.firstObject;
    // TIS can report an enabled mode under a disabled input method.
    // Both must be enabled or TISSelectInputSource returns paramErr.
    NSString *bundle = (__bridge NSString *)TISGetInputSourceProperty(mode, kTISPropertyBundleID);
    if (bundle.length) {
        NSArray *parents = installed(@{
            (__bridge NSString *)kTISPropertyBundleID:bundle,
            (__bridge NSString *)kTISPropertyInputSourceType:(__bridge NSString *)kTISTypeKeyboardInputMethodModeEnabled
        });
        if (parents.count == 1) enableIfNeeded((__bridge TISInputSourceRef)parents.firstObject);
    }
    // The installed list is a snapshot. Refresh after enabling the parent.
    modes = installed(filter);
    if (!modes.count) finish(@"unavailable", @"Apple Pinyin mode disappeared");
    enableIfNeeded((__bridge TISInputSourceRef)modes.firstObject);
    NSArray *available = CFBridgingRelease(TISCreateInputSourceList((__bridge CFDictionaryRef)filter, false));
    if (!available.count) finish(@"unavailable", @"Pinyin is installed but its input method is inactive");
    OSStatus status = TISSelectInputSource((__bridge TISInputSourceRef)available.firstObject);
    if (status) finish(@"unavailable", [NSString stringWithFormat:@"Select failed (%d)", (int)status]);
}

static NSArray *box(CGRect r) {
    return @[@(r.origin.x), @(r.origin.y), @(r.size.width), @(r.size.height)];
}

// Input method UI can run in an XPC service with no NSRunningApplication.
// Resolve its system bundle while the window is still on screen.
static NSString *systemOwner(pid_t pid) {
    NSString *owner = [NSRunningApplication runningApplicationWithProcessIdentifier:pid].bundleIdentifier;
    if ([owner hasPrefix:@"com.apple."]) return owner;
    char path[PROC_PIDPATHINFO_MAXSIZE];
    if (proc_pidpath(pid, path, sizeof(path)) <= 0) return nil;
    NSString *file = [NSString stringWithUTF8String:path];
    if (![file hasPrefix:@"/System/"]) return nil;
    for (NSString *dir = file.stringByDeletingLastPathComponent; dir.length > 1; dir = dir.stringByDeletingLastPathComponent) {
        if ([dir.pathExtension isEqual:@"app"] || [dir.pathExtension isEqual:@"xpc"]) {
            NSString *bundle = [NSBundle bundleWithPath:dir].bundleIdentifier;
            if ([bundle hasPrefix:@"com.apple."]) return bundle;
        }
    }
    return nil;
}

static NSDictionary *visible(void) {
    NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
    NSMutableDictionary *result = [NSMutableDictionary dictionary];
    for (NSDictionary *item in windows) {
        pid_t pid = [item[(__bridge NSString *)kCGWindowOwnerPID] intValue];
        if ([item[(__bridge NSString *)kCGWindowAlpha] doubleValue] <= 0) continue;
        CGRect rect;
        if (!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)item[(__bridge NSString *)kCGWindowBounds], &rect)
            || rect.size.width <= 0 || rect.size.height <= 0) continue;
        // Window IDs are used only to identify appearance and dismissal.
        // No screenshots or window titles from other apps are collected.
        NSNumber *number = item[(__bridge NSString *)kCGWindowNumber];
        NSString *owner = pid == target ? @"editor" : systemOwner(pid);
        result[number] = @{@"bounds":box(rect), @"owner":owner ?: @"unknown",
                           @"layer":item[(__bridge NSString *)kCGWindowLayer]};
    }
    return result;
}

static void key(CGKeyCode code) {
    if (!NSApp.active || !NSApp.keyWindow || ![field isAccessibilityFocused] ||
        ![currentSource() isEqual:pinyin]) finish(@"failed", @"Lost focus or input source");
    for (int down = 1; down >= 0; down--) {
        CGEventRef event = CGEventCreateKeyboardEvent(NULL, code, down);
        CGEventSetFlags(event, 0);
        CGEventPostToPid(target, event);
        CFRelease(event);
    }
}

static void advancePanel(int trial, int step) {
    NSView *client = (NSView *)NSApp.keyWindow.firstResponder;
    id<NSTextInputClient> input = (id)client;
    NSString *label = trial ? @"Route" : @"Trail name";
    NSUInteger start = trial ? 13 : 3;
    static const CGKeyCode keys[] = {kVK_ANSI_Z,kVK_ANSI_H,kVK_ANSI_O,kVK_ANSI_N,kVK_ANSI_G,kVK_ANSI_G,kVK_ANSI_U,kVK_ANSI_O};
    static NSDictionary *opened;
    int delay = 130;
    if (step == 0) {
        field = nil;
        for (NSView *child in client.subviews)
            if (child.isAccessibilityElement && [child.accessibilityLabel isEqual:label]) field = child;
        if (!field) finish(@"failed", @"Missing text control");
        original = [field.accessibilityValue copy];
        [field setAccessibilityFocused:YES];
    } else if (step == 1) {
        [field setAccessibilitySelectedTextRange:NSMakeRange(start, 1)];
        if (!trial) activateSource();
        delay = 1200;
    } else if (step >= 2 && step < 10) {
        if (step == 2) {
            if (!NSEqualRanges(input.selectedRange, NSMakeRange(start, 1)))
                finish(@"failed", @"Wrong initial selection");
            before = visible();
            sample = [@{@"field":label, @"start":@(start)} mutableCopy];
            [samples addObject:sample];
        }
        key(keys[step - 2]);
        if (step == 2 || step == 9) delay = 800;
    } else if (step == 10) {
        NSRange mark = input.markedRange;
        if (!input.hasMarkedText || mark.location != start || !mark.length)
            finish(@"failed", @"Apple Pinyin did not mark the requested range");
        sample[@"mark"] = [field accessibilityStringForRange:mark];
        NSRect anchor = [field accessibilityFrameForRange:mark];
        // Convert AppKit's bottom-left origin to WindowServer coordinates.
        anchor.origin.y = NSMaxY(NSScreen.screens.firstObject.frame) - NSMaxY(anchor);
        sample[@"anchor"] = box(anchor);
        opened = visible();
        key(kVK_Space);
        delay = 900;
    } else {
        NSDictionary *after = visible();
        NSMutableArray *panels = [NSMutableArray array];
        for (NSNumber *number in opened) {
            NSDictionary *window = opened[number];
            if ([before[number] isEqual:window] && [after[number] isEqual:window]) continue;
            NSString *owner = window[@"owner"];
            if ([NSProcessInfo.processInfo.environment[@"GLASSLOOM_RUNNER_ENVIRONMENT"] isEqual:@"github-hosted"]) {
                NSLog(@"Pinyin %@ layer %@ before %@ during %@ after %@", owner, window[@"layer"],
                      before[number][@"bounds"], window[@"bounds"], after[number][@"bounds"]);
            }
            if (before[number] || after[number] || ![owner hasPrefix:@"com.apple."]) continue;
            [panels addObject:@{@"bounds":window[@"bounds"], @"owner":owner}];
        }
        sample[@"windows"] = panels;
        sample[@"committed"] = @(!input.hasMarkedText && [field.accessibilityValue isEqual:
            [original stringByReplacingCharactersInRange:NSMakeRange(start, 1) withString:@"中国"]]);
        if (![sample[@"committed"] boolValue]) finish(@"failed", @"Candidate did not replace selection");
        if (trial) finish(@"measured", @"");
        advancePanel(1, 0);
        return;
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_MSEC * delay), dispatch_get_main_queue(),
                   ^{ advancePanel(trial, step + 1); });
}

__attribute__((constructor)) static void installCandidateReplay(void) {
    if (!getenv("GLASSLOOM_APPKIT_PINYIN")) return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        samples = [NSMutableArray array];
        target = NSProcessInfo.processInfo.processIdentifier;
        advancePanel(0, 0);
    });
}
