// Read the live AppKit peers inside the isolated replay, including popup rows.
static void search_nodes(NSView *node, NSMutableArray *items) {
    if (node.hidden) return;
    if ([node isKindOfClass:[GlassLabelPeer class]] ||
        [node isKindOfClass:[GPGGlassButtonPeer class]] ||
        [node isKindOfClass:NSClassFromString(@"GlassTextPeer")]) {
        [items addObject:node];
    }
    for (NSView *child in node.subviews) search_nodes(child, items);
}

static NSArray *search_peers(void) {
    NSMutableArray *peers = [NSMutableArray array];
    for (NSWindow *w in NSApp.windows) search_nodes(w.contentView, peers);
    return peers;
}

const char *glassloom_search_report(void) {
    static NSString *report;
    NSMutableArray *items = [NSMutableArray array];
    for (NSView *node in search_peers()) {
        NSRect b = [node.window convertRectFromScreen:node.accessibilityFrame];
        NSRect content = [node.window.contentView convertRect:b fromView:nil];
        CGFloat y = node.window.contentView.isFlipped ? NSMinY(content) :
            NSHeight(node.window.contentView.bounds) - NSMaxY(content);
        [items addObject:@{@"label":node.accessibilityLabel ?: @"",
            @"value":node.accessibilityValue ?: [NSNull null], @"role":node.accessibilityRole,
            @"selected":@(node.isAccessibilitySelected), @"focused":@(node.isAccessibilityFocused),
            @"frame":@[@(NSMinX(content)), @(y), @(NSWidth(content)), @(NSHeight(content))]}];
    }
    NSData *data = [NSJSONSerialization dataWithJSONObject:items options:NSJSONWritingSortedKeys error:NULL];
    report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return report.UTF8String;
}

bool glassloom_search_press(const char *label) {
    for (NSView *node in search_peers()) {
        if ([node.accessibilityLabel isEqualToString:@(label)]) return node.accessibilityPerformPress;
    }
    return false;
}
