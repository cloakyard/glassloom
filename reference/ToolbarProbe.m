#import <AppKit/AppKit.h>

// Inspect concrete accessibility elements, without consulting renderer IDs,
// dispatch paths or application model state.
static void collect(id node, NSMutableArray *controls, NSUInteger depth) {
    if (!node || depth > 12 || ![node respondsToSelector:@selector(accessibilityRole)]) return;
    NSString *role = [node accessibilityRole];
    if (([role isEqual:NSAccessibilityTextFieldRole] || [role isEqual:NSAccessibilityRowRole] ||
         [role isEqual:NSAccessibilityRadioButtonRole]) && [node isAccessibilityElement]) {
        [controls addObject:node];
    } else if ([role isEqual:NSAccessibilityStaticTextRole] || [role isEqual:NSAccessibilityButtonRole] || [role isEqual:NSAccessibilityMenuButtonRole] ||
        [role isEqual:NSAccessibilityMenuItemRole]) {
        [controls addObject:node];
    }
    if ([node respondsToSelector:@selector(accessibilityChildren)])
        for (id child in [node accessibilityChildren]) collect(child, controls, depth + 1);
}

static NSString *label(id node) {
    if ([[node accessibilityRole] isEqual:NSAccessibilityStaticTextRole]) return [node accessibilityValue] ?: @"";
    NSString *name = [node accessibilityLabel];
    if (!name.length && [node respondsToSelector:@selector(accessibilityTitle)]) name = [node accessibilityTitle];
    return name ?: @"";
}

// Drive the same label-based actions as the external AT-SPI and UIA clients.
bool probe_toolbar_access(void *view, const char *step) {
    NSMutableArray *nodes = [NSMutableArray array];
    collect((__bridge id)view, nodes, 0);
    for (id node in nodes) {
        NSString *role = [node accessibilityRole];
        if (!strcmp(step, "act-all") && [role isEqual:NSAccessibilityRadioButtonRole] &&
            [label(node) isEqual:@"All"]) return [node accessibilityPerformPress];
        if (!strcmp(step, "act-lake") && [role isEqual:NSAccessibilityRowRole] &&
            [label(node) isEqual:@"Lake"]) return [node accessibilityPerformPress];
        if ([role isEqual:NSAccessibilityTextFieldRole] && [label(node) isEqual:@"Find places"]) {
            if (!strcmp(step, "ax-value")) {
                [node setAccessibilityValue:@"🌊Lake"];
                return true;
            }
            if (!strcmp(step, "ax-range")) {
                [node setAccessibilitySelectedTextRange:NSMakeRange(2, 4)];
                return true;
            }
        }
    }
    return false;
}

// Exercise the real NSTextInputClient with synthetic input-method calls.
// This measures the text client. The system candidate panel is not opened.
bool probe_toolbar_compose(void *view, const char *step) {
    id<NSTextInputClient> client = (__bridge id)view;
    NSRange current = NSMakeRange(NSNotFound, 0);
    if (!strcmp(step, "seed")) {
        [client insertText:@"lake" replacementRange:current];
    } else if (!strcmp(step, "mark")) {
        NSString *input = @"🌊とうきょうわんのちかくのみずうみ";
        [client setMarkedText:input selectedRange:NSMakeRange(input.length, 0)
             replacementRange:NSMakeRange(2, 2)];
    } else if (!strcmp(step, "convert")) {
        [client setMarkedText:@"🌊東京湾" selectedRange:NSMakeRange(2, 3) replacementRange:current];
    } else if (!strcmp(step, "commit")) {
        [client insertText:@"東京" replacementRange:current];
    } else if (!strcmp(step, "preedit")) {
        [client setMarkedText:@"みず" selectedRange:NSMakeRange(2, 0) replacementRange:current];
    } else if (!strcmp(step, "unmark")) {
        [client unmarkText];
    } else {
        return false;
    }
    return true;
}

// Report the candidate anchor in top-left client coordinates, like the PNG.
static NSArray *anchor(id<NSTextInputClient> client, NSRect frame, NSRange range) {
    NSRange actual = range;
    NSRect rect = [client firstRectForCharacterRange:range actualRange:&actual];
    return @[@(NSMinX(rect) - NSMinX(frame)), @(NSMaxY(frame) - NSMaxY(rect)),
             @(rect.size.width), @(rect.size.height)];
}

bool probe_toolbar_record(void *view, const char *directory, const char *step, bool search) {
    id host = (__bridge id)view;
    NSWindow *window = [host window];
    NSMutableArray *controls = [NSMutableArray array], *rows = [NSMutableArray array];
    collect(host, controls, 0);
    for (id node in controls) {
        NSString *role = [node accessibilityRole];
        NSMutableDictionary *info = [@{@"role": role, @"label": label(node),
             @"enabled": @([node isAccessibilityEnabled]), @"focused": @([node isAccessibilityFocused])} mutableCopy];
        if ([role isEqual:NSAccessibilityTextFieldRole]) {
            NSRange range = [node accessibilitySelectedTextRange];
            info[@"subrole"] = [node accessibilitySubrole] ?: @"";
            info[@"value"] = [node accessibilityValue] ?: @"";
            info[@"range"] = @[@(range.location), @(NSMaxRange(range))];
            info[@"selection"] = [node accessibilitySelectedText] ?: @"";
        } else if ([role isEqual:NSAccessibilityRadioButtonRole] || [role isEqual:NSAccessibilityRowRole]) {
            info[@"chosen"] = @([node isAccessibilitySelected]);
        }
        [rows addObject:info];
    }
    NSString *path = [[NSString stringWithUTF8String:directory] stringByAppendingPathComponent:@"tree.json"];
    NSData *old = [NSData dataWithContentsOfFile:path];
    NSMutableArray *result = old ? [NSJSONSerialization JSONObjectWithData:old options:NSJSONReadingMutableContainers error:nil] : [NSMutableArray array];
    NSMutableDictionary *row = [@{@"step": [NSString stringWithUTF8String:step], @"controls": rows,
                        @"key": @(window.isKeyWindow), @"keyboardNavigation": @(NSApp.isFullKeyboardAccessEnabled),
                        @"responder": NSStringFromClass(window.firstResponder.class) ?: @""} mutableCopy];
    if (search) {
        // Only the synthetic Find places example requests input data.
        id<NSTextInputClient> client = host;
        NSRange selected = [client selectedRange];
        if (selected.location != NSNotFound && selected.location <= 64) {
            NSRange actual = NSMakeRange(0, 0);
            NSAttributedString *value = [client attributedSubstringForProposedRange:NSMakeRange(0, 64)
                                                                        actualRange:&actual];
            row[@"editor"] = @{@"value": value.string ?: @"", @"start": @(selected.location),
                               @"end": @(NSMaxRange(selected))};
            NSView *content = window.contentView;
            NSRect frame = [window convertRectToScreen:[content convertRect:content.bounds toView:nil]];
            row[@"clientWidth"] = @(frame.size.width);
            row[@"selectionRect"] = anchor(client, frame, selected);
            if ([client hasMarkedText]) {
                NSRange marked = [client markedRange];
                row[@"marked"] = @[@(marked.location), @(NSMaxRange(marked))];
                row[@"markedRect"] = anchor(client, frame, marked);
            }
        }
    }
    [result addObject:row];
    NSData *data = [NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:nil];
    return [data writeToFile:path atomically:YES];
}
