#import <QuartzCore/CAMetalLayer.h>
// In-process only. Query AppKit accessibility outside the GPUI app borrow.
static BOOL replay_text_peer(NSView *node) {
    return getenv("GLASS_REPLAY_TEXT_PEERS") &&
        [node isKindOfClass:NSClassFromString(@"GlassTextPeer")] &&
        ![node.accessibilitySubrole isEqualToString:NSAccessibilitySecureTextFieldSubrole] &&
        ([node.accessibilityRole isEqualToString:NSAccessibilityTextAreaRole] ||
         [node.accessibilityRole isEqualToString:NSAccessibilityTextFieldRole]);
}
static void control_peers(NSView *node, NSMutableArray *peers) {
    if (node.hidden) return;
    if ((getenv("GLASS_REPLAY_TAB_PEERS") && [node isKindOfClass:NSClassFromString(@"GlassFlatTab")]) ||
        replay_text_peer(node) || [node isKindOfClass:[GPGGlassButtonPeer class]] ||
        [node isKindOfClass:NSClassFromString(@"GPGGlassSliderPeer")]) [peers addObject:node];
    for (NSView *child in node.subviews) control_peers(child, peers);
}

const char *glassloom_control_peers(const char *action) {
    NSMutableArray *peers = [NSMutableArray array];
    if (getenv("GLASS_REPLAY_KEY_WINDOW")) {
        if (NSApp.keyWindow) control_peers(NSApp.keyWindow.contentView, peers);
    } else {
        for (NSWindow *w in NSApp.windows) control_peers(w.contentView, peers);
    }
    NSMutableArray *items = [NSMutableArray array];
    for (NSView *node in peers) {
        if (action && [@(action) isEqualToString:[@"focus " stringByAppendingString:node.accessibilityLabel ?: @""]]) {
            [node setAccessibilityFocused:YES];
            return "true";
        }
        if (action && [node.accessibilityLabel isEqualToString:@(action)]) {
            BOOL performed = [node.accessibilityRole isEqualToString:NSAccessibilitySliderRole]
                ? node.accessibilityPerformIncrement : node.accessibilityPerformPress;
            return performed ? "true" : "false";
        }
        NSRect b = [node.window convertRectFromScreen:node.accessibilityFrame];
        NSRect content = [node.window.contentView convertRect:b fromView:nil];
        CGFloat y = node.window.contentView.isFlipped ? NSMinY(content) :
            NSHeight(node.window.contentView.bounds) - NSMaxY(content);
        NSDictionary *item = @{@"label":node.accessibilityLabel ?: @"", @"role":node.accessibilityRole,
            @"value":node.accessibilityValue ?: NSNull.null, @"enabled":@(node.isAccessibilityEnabled),
            @"focused":@(node.isAccessibilityFocused),
            @"frame":@[@(NSMinX(content)), @(y), @(NSWidth(content)), @(NSHeight(content))]};
        if (replay_text_peer(node)) {
            NSRange range = node.accessibilitySelectedTextRange;
            NSMutableDictionary *text = item.mutableCopy;
            text[@"selection"] = @[@(range.location), @(NSMaxRange(range))];
            item = text;
        }
        if ([node isKindOfClass:NSClassFromString(@"GlassFlatTab")]) {
            NSMutableDictionary *tab = item.mutableCopy;
            tab[@"parent"] = node.superview.accessibilityLabel ?: @"";
            item = tab;
        }
        [items addObject:item];
    }
    if (action) return "false";
    NSData *data = [NSJSONSerialization dataWithJSONObject:items options:NSJSONWritingSortedKeys error:nil];
    static NSString *report;
    report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return report.UTF8String;
}

// Title bar clicks stay inside the replay process, even if another
// application becomes active between the preceding sample and the action.
bool glassloom_window_button(bool close) {
    NSWindow *key = NSApp.keyWindow;
    NSButton *button = [key standardWindowButton:close ? NSWindowCloseButton : NSWindowMiniaturizeButton];
    if (!key || !button.enabled) return false;
    [button performClick:nil];
    return true;
}
const char *glassloom_document_windows(void) {
    NSMutableArray *items = [NSMutableArray array];
    for (NSWindow *window in NSApp.windows) {
        if ((!window.visible && !window.miniaturized) || !window.title.length) continue;
        [items addObject:@{@"title":window.title, @"number":@(window.windowNumber),
                           @"key":@(window.keyWindow), @"level":@(window.level),
                           @"minimized":@(window.miniaturized), @"hidesOnDeactivate":@(window.hidesOnDeactivate)}];
    }
    NSData *data = [NSJSONSerialization dataWithJSONObject:items options:NSJSONWritingSortedKeys error:nil];
    static NSString *report;
    report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return report.UTF8String;
}

// Synthetic GPUI input bypasses the native event wakeup. Give the AppKit
// display layer an opportunity to present before capturing this window.
void glassloom_document_redraw(void) {
    for (NSView *view in NSApp.keyWindow.contentView.subviews) {
        if ([view.layer isKindOfClass:[CAMetalLayer class]]) [view.layer setNeedsDisplay];
    }
}
