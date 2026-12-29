// Compiled into the isolated outline recorder only. Call between GPUI updates.
static GlassOutline *sidebarTree(NSView *node) {
    if (node.hidden) return nil;
    if ([node isKindOfClass:GlassOutline.class]) return (GlassOutline *)node;
    for (NSView *child in node.subviews) {
        GlassOutline *tree = sidebarTree(child);
        if (tree) return tree;
    }
    return nil;
}

const char *glassloom_control_peers(const char *action) {
    GlassOutline *tree = nil;
    for (NSWindow *window in NSApp.windows) {
        tree = sidebarTree(window.contentView);
        if (tree) break;
    }
    if (!tree) return "null";
    // Keep the queried elements alive so we can check identity through reorders.
    static NSMutableArray *retained;
    if (!retained) retained = [NSMutableArray array];
    NSMutableArray *rows = [NSMutableArray array];
    for (GlassOutlineNode *node in tree.accessibilityRows) {
        NSString *title = node.accessibilityLabel;
        if (action) {
            if ([title isEqualToString:@(action)]) return node.accessibilityPerformPress ? "true" : "false";
            for (NSString *verb in @[@"Expand", @"Collapse"]) {
                if (![[NSString stringWithFormat:@"%@_%@", verb, title] isEqualToString:@(action)]) continue;
                if (![node isAccessibilitySelectorAllowed:@selector(setAccessibilityExpanded:)]) return "false";
                node.accessibilityExpanded = [verb isEqualToString:@"Expand"];
                return "true";
            }
            continue;
        }
        if (![retained containsObject:node]) [retained addObject:node];
        NSRect rect = node.accessibilityFrame;
        if (!NSIsEmptyRect(rect)) rect = [tree convertRect:[tree.window convertRectFromScreen:rect] fromView:nil];
        [rows addObject:@{@"label":title, @"role":node.accessibilityRole,
            @"index":@(node.accessibilityIndex), @"level":@(node.accessibilityDisclosureLevel),
            @"id":@([retained indexOfObjectIdenticalTo:node]), @"badge":node.accessibilityValue ?: NSNull.null,
            @"branch":@([node isAccessibilitySelectorAllowed:@selector(setAccessibilityExpanded:)]),
            @"expanded":@(node.isAccessibilityExpanded), @"selected":@(node.isAccessibilitySelected),
            @"focused":@(node.isAccessibilityFocused), @"enabled":@(node.isAccessibilityEnabled),
            @"frame":@[@(rect.origin.x),@(rect.origin.y),@(rect.size.width),@(rect.size.height)]}];
    }
    if (action) return "false";
    NSDictionary *data = @{@"role":tree.accessibilityRole, @"label":tree.accessibilityLabel ?: @"",
       @"focused":@(tree.isAccessibilityFocused), @"rows":rows, @"events":sidebarEvents ?: @[],
       @"visible":[tree.accessibilityVisibleRows valueForKey:@"accessibilityLabel"],
       @"selected":[tree.accessibilitySelectedRows valueForKey:@"accessibilityLabel"]};
    NSData *payload = [NSJSONSerialization dataWithJSONObject:data options:NSJSONWritingSortedKeys error:nil];
    [sidebarEvents removeAllObjects];
    static NSString *report;
    report = [[NSString alloc] initWithData:payload encoding:NSUTF8StringEncoding];
    return report.UTF8String;
}
