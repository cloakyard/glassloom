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
    for (NSWindow *w in NSApp.windows) control_peers(w.contentView, peers);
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
