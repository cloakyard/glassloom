#import <AppKit/AppKit.h>

// Use AppKit's public accessibility interface, independently of Glassloom's
// view classes and IDs. A weak map detects replacement of a retained row.
static NSNumber *identity(id element) {
    static NSMapTable *identities;
    static NSUInteger next;
    if (!identities) identities = [NSMapTable weakToStrongObjectsMapTable];
    NSNumber *token = [identities objectForKey:element];
    if (!token) {
        token = @(++next);
        [identities setObject:token forKey:element];
    }
    return token;
}

static NSArray *children(NSView *host, NSString *role) {
    NSMutableArray *matches = [NSMutableArray array];
    for (id child in host.accessibilityChildren)
        if ([[child accessibilityRole] isEqual:role]) [matches addObject:child];
    return matches;
}

// Commands belong to the menu that owns focus. Inspect just that subtree
// so looking up a command never materializes the outline's offscreen rows.
static NSArray *menuItems(NSView *host) {
    NSMutableArray *items = [NSMutableArray array];
    for (NSView *menu in children(host, NSAccessibilityMenuRole))
        [items addObjectsFromArray:children(menu, NSAccessibilityMenuItemRole)];
    return items;
}

static NSString *label(id element) { return [element accessibilityLabel] ?: @""; }

// Keep the exact objects returned by a range query across paints. A
// stale action must never hit the row that moved into a deleted slot.
static NSArray<NSView *> *previous;
static NSView *removed;

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
// The probe runs on the main thread inside GPUI's update. Invoke the
// accessibility selector on a subsequent AppKit turn, like an external client.
bool probe_outline_action(void *view, uint8_t action, const char *name) {
    NSView *host = (__bridge NSView *)view;
    NSView *tree = children(host, NSAccessibilityOutlineRole).firstObject;
    if (action == 8) {
        if (!removed || ![label(removed) isEqual:[NSString stringWithUTF8String:name]] ||
            removed.isAccessibilityEnabled || removed.isAccessibilityElement) return false;
        dispatch_async(dispatch_get_main_queue(), ^{
            if ([removed accessibilityPerformPress]) abort();
        });
        return true;
    }
    NSArray *targets = action == 3 ? tree.accessibilityColumns :
                       action == 4 ? menuItems(host) : tree.accessibilityRows;
    for (NSView *node in targets) {
        if (![label(node) isEqual:[NSString stringWithUTF8String:name]]) continue;
        if (!node.isAccessibilityEnabled) {
            NSLog(@"Disabled AppKit target %s (%@)", name, node.accessibilityRole);
            return false;
        }
        if (action == 6) {
            if (![node.accessibilityActionNames containsObject:NSAccessibilityScrollToVisibleAction]) return false;
            dispatch_async(dispatch_get_main_queue(), ^{
                [node accessibilityPerformAction:NSAccessibilityScrollToVisibleAction];
            });
            return true;
        }
        SEL selector = action == 7 ? @selector(setAccessibilityFocused:) : action == 1 || action == 2 ? @selector(setAccessibilityDisclosed:) :
                       action == 5 ? @selector(accessibilityPerformShowMenu) : @selector(accessibilityPerformPress);
        if (![node isAccessibilitySelectorAllowed:selector]) {
            NSLog(@"Unavailable AppKit action %@ on %s", NSStringFromSelector(selector), name);
            return false;
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            if (action == 7) {
                node.accessibilityFocused = YES;
            } else if (action == 1 || action == 2) {
                [node setAccessibilityDisclosed:action == 1];
            } else if (action == 5) {
                if (![node accessibilityPerformShowMenu]) abort();
            } else if (![node accessibilityPerformPress]) abort();
        });
        return true;
    }
    NSLog(@"No accessible target for %s among %@", name, targets);
    return false;
}

bool probe_outline_record(void *view, const char *file, const char *step, const char *input, bool navigation) {
    NSView *host = (__bridge NSView *)view;
    NSArray *outlines = children(host, NSAccessibilityOutlineRole);
    if (outlines.count != 1) {
        NSLog(@"Expected one outline, found %@ in %@", outlines, host.accessibilityChildren);
        return false;
    }
    NSView *tree = outlines.firstObject;
    NSRect frame = tree.accessibilityFrame;
    NSMutableArray *rows = [NSMutableArray array], *headers = [NSMutableArray array],
                   *menu = [NSMutableArray array], *headings = [NSMutableArray array];
    for (NSView *column in tree.accessibilityColumns) {
        [headers addObject:@[label(column), @(column.accessibilityIndex), @(NSWidth(column.accessibilityFrame))]];
    }
    for (NSView *node in tree.accessibilityChildren)
        if ([node.accessibilityRole isEqual:@"AXHeading"]) [headings addObject:label(node)];
    for (NSView *row in tree.accessibilityVisibleRows) {
        NSRect rect = row.accessibilityFrame;
        NSMutableArray *cells = [NSMutableArray array];
        for (NSView *cell in row.accessibilityChildren) {
            if (![cell.accessibilityRole isEqual:NSAccessibilityCellRole]) return false;
            [cells addObject:label(cell)];
        }
        if (![row.accessibilityRole isEqual:NSAccessibilityRowRole] || !row.isAccessibilityEnabled) return false;
        [rows addObject:@{@"name":label(row), @"token":identity(row), @"index":@(row.accessibilityIndex),
            @"level":@(row.accessibilityDisclosureLevel), @"selected":@(row.isAccessibilitySelected),
            @"focused":@(row.isAccessibilityFocused), @"cells":cells,
            @"expanded":[row isAccessibilitySelectorAllowed:@selector(setAccessibilityDisclosed:)] ?
                @(row.isAccessibilityDisclosed) : NSNull.null,
            @"y":@(NSMaxY(frame)-NSMaxY(rect)), @"height":@(NSHeight(rect))}];
    }
    for (NSView *item in menuItems(host)) {
        [menu addObject:@[label(item), @(item.isAccessibilityEnabled), @(item.isAccessibilityFocused)]];
    }
    NSDictionary *state = @{@"step":[NSString stringWithUTF8String:step],
        @"action":[NSString stringWithUTF8String:input], @"name":label(tree), @"token":identity(tree),
        @"count":@(tree.accessibilityRowCount), @"focused":@(tree.isAccessibilityFocused),
        @"selected":[tree.accessibilitySelectedRows valueForKey:@"accessibilityLabel"],
        @"headers":headers, @"headings":headings, @"rows":rows, @"menu":menu};
    if (navigation) {
        NSUInteger count = [tree accessibilityArrayAttributeCount:NSAccessibilityRowsAttribute];
        if (count != tree.accessibilityRowCount) return false;
        NSMutableArray *pages = [NSMutableArray array], *order = [NSMutableArray array];
        for (NSUInteger i = 0; i < count; i += 3) {
            NSArray *page = [tree accessibilityArrayAttributeValues:NSAccessibilityRowsAttribute index:i maxCount:3];
            if (page.count != MIN(3, count - i)) return false;
            [pages addObjectsFromArray:page];
        }
        if ([tree accessibilityArrayAttributeValues:NSAccessibilityRowsAttribute index:count maxCount:3].count ||
            ![pages isEqualToArray:tree.accessibilityRows]) return false;
        for (NSView *row in pages) {
            BOOL visible = [tree.accessibilityVisibleRows containsObject:row];
            if (row.accessibilityParent != tree || !row.isAccessibilityEnabled ||
                (!visible && (!NSIsEmptyRect(row.accessibilityFrame) || row.accessibilityChildren.count))) {
                NSLog(@"Unexpected accessibility row %@ at %s", label(row), step);
                return false;
            }
            [order addObject:@{@"name":label(row), @"index":@(row.accessibilityIndex),
                @"token":identity(row), @"visible":@(visible), @"selected":@(row.isAccessibilitySelected),
                @"level":@(row.accessibilityDisclosureLevel)}];
        }
        for (NSView *old in previous) {
            if (![pages containsObject:old]) {
                if (old.isAccessibilityEnabled || old.isAccessibilityElement) return false;
                if ([label(old) isEqual:@"Shared"] || [label(old) isEqual:@"Icons"]) removed = old;
            }
        }
        previous = [pages copy];
        NSMutableDictionary *full = [state mutableCopy];
        full[@"order"] = order;
        state = full;
    }
    NSData *data = [NSJSONSerialization dataWithJSONObject:state options:NSJSONWritingSortedKeys error:NULL];
    if (!data) return false;
    FILE *out = fopen(file, "a");
    if (!out) return false;
    bool ok = fwrite(data.bytes, 1, data.length, out) == data.length && fputc('\n', out) != EOF;
    return fclose(out) == 0 && ok;
}

#pragma clang diagnostic pop
