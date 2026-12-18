// Linked only into the Trail notes replay. Drive AppKit's real text client
// without changing the runner's keyboard layout or installing an input source.
#import <AppKit/AppKit.h>

static NSView *editor(NSView *root) {
    if ([root isKindOfClass:NSClassFromString(@"GPUIView")]) return root;
    for (NSView *child in root.subviews) {
        NSView *view = editor(child);
        if (view) return view;
    }
    return nil;
}

static void require(BOOL ok, NSString *reason) {
    if (!ok) {
        NSLog(@"Text input failure: %@", reason);
        exit(1);
    }
}

static NSArray *coordinates(NSRect rect) {
    return @[@(NSMinX(rect)), @(NSMinY(rect)), @(NSWidth(rect)), @(NSHeight(rect))];
}

static void compareRect(id<NSTextInputClient> input, NSView *node, NSRange query,
                        NSRange expected, NSString *stage) {
    NSRange actual = NSMakeRange(NSNotFound, 0);
    NSRect rect = [input firstRectForCharacterRange:query actualRange:&actual];
    NSRect ax = [node accessibilityFrameForRange:expected];
    NSDictionary *row = @{@"stage": stage, @"field": node.accessibilityLabel,
        @"query": @[@(query.location), @(query.length)], @"actual": @[@(actual.location), @(actual.length)],
        @"rect": coordinates(rect), @"ax": coordinates(ax)};
    NSData *data = [NSJSONSerialization dataWithJSONObject:row options:0 error:nil];
    printf("ime %s\n", [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding].UTF8String);
    fflush(stdout);
    require(NSEqualRanges(actual, expected), [NSString stringWithFormat:@"%@ expected %@", row, NSStringFromRange(expected)]);
    require(!NSIsEmptyRect(ax) && !NSIsEmptyRect(rect) &&
            fabs(NSMinX(rect)-NSMinX(ax)) < 1 && fabs(NSMinY(rect)-NSMinY(ax)) < 1 &&
            fabs(NSMaxX(rect)-NSMaxX(ax)) < 1 && fabs(NSMaxY(rect)-NSMaxY(ax)) < 1,
            [NSString stringWithFormat:@"Inconsistent screen coordinates %@", row]);
    require(NSEqualRects(rect, [input firstRectForCharacterRange:query actualRange:NULL]), stage);
}

static void advance(int trial, int step) {
    NSView *view = editor(NSApp.keyWindow.contentView);
    NSString *label = trial ? @"Route" : @"Trail name";
    NSView *node = nil;
    for (NSView *child in view.subviews) {
        if (child.isAccessibilityElement && [child.accessibilityLabel isEqual:label]) node = child;
    }
    if (!node && step == 0) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 5), dispatch_get_main_queue(),
                       ^{ advance(trial, step); });
        return;
    }
    require(node != nil, label);
    id<NSTextInputClient> input = (id)view;
    static NSString *original;
    NSRange selected = NSMakeRange(trial ? 43 : 3, 1);
    NSRange implicit = NSMakeRange(NSNotFound, 0);
    NSString *text = @"🌊東京湾 North South West Return";
    NSRange mark = NSMakeRange(selected.location, text.length);
    switch (step) {
        case 0:
            original = [node.accessibilityValue copy];
            [node setAccessibilityFocused:YES];
            break;
        case 1:
            [node setAccessibilitySelectedTextRange:selected];
            break;
        case 2:
            require(NSEqualRanges(input.selectedRange, selected), @"initial selection");
            if (trial) {
                // The rectangle for a line break belongs to the preceding line.
                NSRange line = [node accessibilityRangeForLine:0];
                compareRect(input, node, NSMakeRange(0, original.length), line, @"hard break");
            }
            [input setMarkedText:[[NSAttributedString alloc] initWithString:text]
                   selectedRange:NSMakeRange(text.length, 0) replacementRange:implicit];
            break;
        case 3: {
            require(input.hasMarkedText && NSEqualRanges(input.markedRange, mark), @"marked text");
            require(NSEqualRanges(input.selectedRange, NSMakeRange(NSMaxRange(mark), 0)), @"end of mark");
            NSRange actual = implicit;
            NSAttributedString *substring = [input attributedSubstringForProposedRange:mark actualRange:&actual];
            require([substring.string isEqual:text] && NSEqualRanges(actual, mark), @"attributed substring");
            NSRange oversized = NSMakeRange(0, original.length + text.length + 10);
            NSAttributedString *clipped = [input attributedSubstringForProposedRange:oversized actualRange:NULL];
            require([clipped.string isEqual:node.accessibilityValue], @"clipped substring without output pointer");
            NSUInteger line = [node accessibilityLineForIndex:mark.location];
            NSRange first = NSIntersectionRange(mark, [node accessibilityRangeForLine:line]);
            require(first.length && (trial ? first.length < mark.length : first.length == mark.length), @"wrap");
            compareRect(input, node, mark, first, @"first fragment");
            compareRect(input, node, input.selectedRange, input.selectedRange, @"end caret");
            [input setMarkedText:text selectedRange:NSMakeRange(2, 0) replacementRange:implicit];
            break;
        }
        case 4: {
            NSRange inside = NSMakeRange(mark.location + 2, 0);
            require(NSEqualRanges(input.selectedRange, inside), @"caret after emoji");
            compareRect(input, node, inside, inside, @"inside caret");
            [input setMarkedText:@"" selectedRange:NSMakeRange(0, 0) replacementRange:implicit];
            break;
        }
        case 5:
            require(!input.hasMarkedText && NSEqualRanges(input.selectedRange, selected) &&
                    [node.accessibilityValue isEqual:original], @"cancelled replacement");
            [input setMarkedText:@"みず" selectedRange:NSMakeRange(2, 0) replacementRange:implicit];
            break;
        case 6:
            require(input.hasMarkedText, @"second conversion");
            [input insertText:@"東京" replacementRange:implicit];
            break;
        case 7:
            require(!input.hasMarkedText && NSEqualRanges(input.selectedRange, NSMakeRange(selected.location + 2, 0)) &&
                    [node.accessibilityValue isEqual:[original stringByReplacingCharactersInRange:selected withString:@"東京"]],
                    @"committed replacement");
            if (trial) {
                puts("text input complete");
                exit(0);
            }
            advance(1, 0);
            return;
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 4), dispatch_get_main_queue(),
                   ^{ advance(trial, step + 1); });
}

__attribute__((constructor)) static void installTextInputReplay(void) {
    if (getenv("GLASSLOOM_APPKIT_IME")) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(),
                       ^{ advance(0, 0); });
    }
}
