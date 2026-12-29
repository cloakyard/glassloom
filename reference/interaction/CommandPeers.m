// Only the isolated recorder uses this GPUIApplication override. A hidden
// NSWindow cannot become main. Supply one main-window identity to the GPUI
// validation callback without activating the app or ordering any window.
static __weak NSWindow *commandMain;
static NSWindow *command_main(id self, SEL selector) {
    return commandMain;
}

bool glassloom_main_command_window(const char *name) {
    static bool hooked;
    if (!hooked) {
        Method method = class_getInstanceMethod([NSApplication class], @selector(mainWindow));
        if (!class_addMethod(NSApp.class, @selector(mainWindow), (IMP)command_main,
                             method_getTypeEncoding(method))) return false;
        hooked = true;
    }
    for (NSWindow *window in NSApp.windows) {
        if ([window.title isEqualToString:@(name)] && !window.isVisible && !window.isKeyWindow) {
            commandMain = window;
            return NSApp.mainWindow == window;
        }
    }
    return false;
}

// Sample after releasing GPUI's App borrow. AppKit asks GPUI to validate every item.
const char *glassloom_commands(const char *action) {
    NSMutableDictionary *groups = [NSMutableDictionary dictionary];
    NSMenuItem *chosen = nil;
    for (NSMenuItem *root in NSApp.mainMenu.itemArray) {
        if (![@[@"Notebook",@"Edit",@"File",@"View"] containsObject:root.title]) continue;
        NSMenu *menu = root.submenu;
        [menu update];
        NSMutableArray *items = [NSMutableArray array];
        for (NSMenuItem *item in menu.itemArray) {
            [items addObject:@{@"title":item.title, @"enabled":@(item.isEnabled),
                @"key":item.keyEquivalent, @"flags":@(item.keyEquivalentModifierMask),
                @"separator":@(item.isSeparatorItem), @"tag":@(item.tag)}];
            if (!item.isSeparatorItem && [item.title isEqualToString:@(action)]) chosen = item;
        }
        groups[root.title] = items;
    }
    NSDictionary *result = @{@"menus":groups,@"target":NSApp.mainWindow.title ?: @"",
        @"accepted":@(chosen.isEnabled), @"visible":@(NSApp.mainWindow.isVisible)};
    NSData *data = [NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingSortedKeys error:nil];
    static NSString *report;
    report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (chosen.isEnabled) [chosen.menu performActionForItemAtIndex:[chosen.menu indexOfItem:chosen]];
    return report.UTF8String;
}

static void command_rows(NSView *node, NSMutableArray *items) {
    if (node.hidden) return;
    if ([node isKindOfClass:[GPGGlassButtonPeer class]] &&
        [node.accessibilityRole isEqualToString:NSAccessibilityMenuItemRole]) [items addObject:node];
    for (NSView *child in node.subviews) command_rows(child, items);
}

const char *glassloom_menu_rows(void) {
    NSMutableArray *peers = [NSMutableArray array];
    command_rows(commandMain.contentView,peers);
    NSMutableArray *rows = [NSMutableArray array];
    for (NSView *node in peers) {
        NSRect b = [node.window convertRectFromScreen:node.accessibilityFrame];
        NSRect content = [node.window.contentView convertRect:b fromView:nil];
        CGFloat y = node.window.contentView.isFlipped ? NSMinY(content) :
            NSHeight(node.window.contentView.bounds) - NSMaxY(content);
        [rows addObject:@{@"label":node.accessibilityLabel ?: @"",
            @"enabled":@(node.isAccessibilityEnabled), @"focused":@(node.isAccessibilityFocused),
            @"frame":@[@(NSMinX(content)), @(y), @(NSWidth(content)), @(NSHeight(content))]}];
    }
    NSData *data = [NSJSONSerialization dataWithJSONObject:rows options:NSJSONWritingSortedKeys error:nil];
    static NSString *report;
    report = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return report.UTF8String;
}

bool glassloom_command_press(const char *label) {
    NSMutableArray *peers = [NSMutableArray array];
    command_rows(commandMain.contentView,peers);
    for (NSView *node in peers) {
        if ([node.accessibilityLabel isEqualToString:@(label)]) return node.accessibilityPerformPress;
    }
    return false;
}
