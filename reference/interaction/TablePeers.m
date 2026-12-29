// Linked only into the hidden TableReplay process. Read the same AppKit
// peer clients receive, including rows outside the painted viewport.
static GlassOutline *find_table(NSView *view) {
    if ([view isKindOfClass:[GlassOutline class]] && !view.hidden) return (GlassOutline *)view;
    for (NSView *child in view.subviews) {
        GlassOutline *match = find_table(child);
        if (match) return match;
    }
    return nil;
}

const char *glassloom_read_table(void) {
    static NSString *report;
    for (NSWindow *window in NSApp.windows) {
        GlassOutline *peer = find_table(window.contentView);
        if (!peer) continue;
        NSMutableArray *rows = [NSMutableArray array], *columns = [NSMutableArray array];
        NSMutableArray *selected = [NSMutableArray array], *visible = [NSMutableArray array];
        for (GlassOutlineNode *node in peer.accessibilityColumns)
            [columns addObject:@[node.accessibilityLabel, @(node.accessibilityIndex),
                @(node.isAccessibilityFocused), @(NSWidth(node.accessibilityFrame))]];
        for (GlassOutlineNode *node in peer.accessibilityRows)
            [rows addObject:@[node.accessibilityLabel, @(node.accessibilityIndex),
                @(node.isAccessibilitySelected), @(node.isAccessibilityFocused),
                @(node.isAccessibilityExpanded), @(node.accessibilityDisclosureLevel)]];
        for (GlassOutlineNode *node in peer.accessibilitySelectedRows)
            [selected addObject:@(node.accessibilityIndex)];
        for (GlassOutlineNode *node in peer.accessibilityVisibleRows)
            [visible addObject:@[@(node.accessibilityIndex), @(NSHeight(node.accessibilityFrame)), [node.accessibilityChildren valueForKey:@"accessibilityValue"]]];
        NSDictionary *tree = @{@"label": peer.accessibilityLabel, @"role": peer.accessibilityRole,
            @"columns": columns, @"rows": rows, @"selected": selected, @"visible": visible};
        NSData *data = [NSJSONSerialization dataWithJSONObject:tree options:NSJSONWritingSortedKeys error:NULL];
        report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        return report.UTF8String;
    }
    return "null";
}
