// Only the active content of the hidden toolbar replay belongs to this process.
static void toolbar_nodes(NSView *node, NSMutableArray *items) {
    if (node.hidden) return;
    if ([node isKindOfClass:[GPGGlassButtonPeer class]] ||
        [node isKindOfClass:[GPGMenuPeer class]]) [items addObject:node];
    for (NSView *child in node.subviews) toolbar_nodes(child, items);
}

static NSArray *toolbar_peers(void) {
    NSMutableArray *peers = [NSMutableArray array];
    for (NSWindow *w in NSApp.windows) toolbar_nodes(w.contentView, peers);
    return peers;
}

const char *glassloom_toolbar_report(void) {
    static NSString *report;
    NSMutableArray *items = [NSMutableArray array];
    for (NSView *node in toolbar_peers()) {
        NSRect b = [node.window convertRectFromScreen:node.accessibilityFrame];
        NSRect content = [node.window.contentView convertRect:b fromView:nil];
        CGFloat y = node.window.contentView.isFlipped ? NSMinY(content) :
            NSHeight(node.window.contentView.bounds) - NSMaxY(content);
        [items addObject:@{@"label":node.accessibilityLabel ?: @"",
            @"role":node.accessibilityRole, @"enabled":@(node.isAccessibilityEnabled),
            @"focused":@(node.isAccessibilityFocused),
            @"frame":@[@(NSMinX(content)), @(y), @(NSWidth(content)), @(NSHeight(content))]}];
    }
    NSData *data = [NSJSONSerialization dataWithJSONObject:items options:NSJSONWritingSortedKeys error:NULL];
    report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return report.UTF8String;
}

bool glassloom_toolbar_press(const char *label) {
    for (NSView *node in toolbar_peers()) {
        if ([node isKindOfClass:[GPGGlassButtonPeer class]] &&
            [node.accessibilityLabel isEqualToString:@(label)]) return node.accessibilityPerformPress;
    }
    return false;
}
