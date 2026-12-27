// Headless. From the repository root:
// xcrun clang -O2 -fobjc-arc -framework AppKit reference/interaction/TextCellRanges.m crates/glassloom/src/button_access.m -o /tmp/text-cell-ranges
#import "../../crates/glassloom/src/editor/mac.m"
#import <time.h>

static void require(BOOL ok, const char *message) {
    if (!ok) {
        fprintf(stderr, "%s\n", message);
        exit(1);
    }
}

// Previous linear geometry lookup, with the count cached so the comparison
// does not rely on the extra cost of Objective-C property access in the loop.
static NSRect linear(const TextCell *cells, NSUInteger count, NSRange range) {
    NSRect frame = NSZeroRect;
    for (NSUInteger i = 0; i < count; ++i) {
        TextCell cell = cells[i];
        if (!range.length) {
            if (!NSLocationInRange(range.location, cell.range) &&
                range.location != cell.range.location) continue;
            frame = cell.frame;
            frame.origin.x = cell.leading;
            frame.size.width = 1;
            break;
        }
        if (NSIntersectionRange(range, cell.range).length) frame = NSUnionRect(frame, cell.frame);
    }
    return frame;
}

static NSUInteger checkRanges(void) {
    // Logical order. The middle run reads right to left. A soft wrap, a
    // multi-unit grapheme, a hard break and the last empty row follow.
    const TextCell source[] = {
        {{0, 1}, {{2, 0}, {8, 18}}, 2},
        {{1, 1}, {{18, 0}, {8, 18}}, 26},
        {{2, 1}, {{10, 0}, {8, 18}}, 18},
        {{3, 2}, {{0, 18}, {9, 18}}, 0},
        {{5, 5}, {{9, 18}, {14, 18}}, 9},
        {{10, 1}, {{23, 18}, {1, 18}}, 23},
        {{11, 0}, {{0, 36}, {0, 18}}, 0}
    };
    enum { Count = sizeof(source) / sizeof(source[0]) };
    NSUInteger cases = 0;
    for (NSUInteger mask = 0; mask < (1u << Count); ++mask) {
        TextCell visible[Count];
        NSUInteger count = 0;
        for (NSUInteger i = 0; i < Count; ++i)
            if (mask & (1u << i)) visible[count++] = source[i];
        for (NSUInteger start = 0; start <= 11; ++start) {
            for (NSUInteger end = start; end <= 11; ++end) {
                NSRange query = NSMakeRange(start, end - start);
                NSRect expected = linear(visible, count, query);
                NSRect actual = textCellFrame(visible, count, query);
                require(NSEqualRects(expected, actual), "Visible UTF-16 range mismatch");
                ++cases;
            }
        }
    }
    // A live insertion at the wrap can use the previous row's trailing edge.
    NSData *all = [NSData dataWithBytes:source length:sizeof(source)];
    TextState state = {.start = 3, .end = 3, .caret = {{26, 0}, {1, 18}}};
    NSRange insertion = NSMakeRange(3, 0);
    require(NSEqualRects(textRangeFrame(&state, all, insertion), state.caret), "Wrap affinity");
    require(NSEqualRects(textRangeFrame(&state, nil, insertion), state.caret), "Caret without cells");
    state.end = 5;
    require(NSEqualRects(textRangeFrame(&state, all, insertion), NSMakeRect(0, 18, 1, 18)),
            "A selection must defer to the next row");
    return cases;
}

static void checkIndices(void) {
    GlassTextPeer *peer = [[GlassTextPeer alloc] initWithFrame:NSZeroRect];
    peer.snapshot = (TextState){.kind = Document};
    peer.text = @"a😀\nb";
    NSRange lines[] = {{0, 4}, {4, 1}};
    peer.lines = [NSData dataWithBytes:lines length:sizeof(lines)];
    for (NSNumber *number in @[@(NSIntegerMin), @(-1), @6, @(NSIntegerMax)]) {
        NSInteger index = number.integerValue;
        require([peer accessibilityRangeForIndex:index].location == NSNotFound, "Bad text index");
        require([peer accessibilityLineForIndex:index] == NSNotFound, "Bad line index");
        require([peer accessibilityRangeForLine:index].location == NSNotFound, "Bad line number");
    }
    require(NSEqualRanges([peer accessibilityRangeForIndex:2], NSMakeRange(1, 2)), "Surrogate");
    require(NSEqualRanges([peer accessibilityRangeForIndex:5], NSMakeRange(5, 0)), "Text end");
    require([peer accessibilityLineForIndex:3] == 0 && [peer accessibilityLineForIndex:4] == 1 &&
            [peer accessibilityLineForIndex:5] == 1,
            "Line boundary");
    require(NSEqualRanges([peer accessibilityRangeForLine:1], lines[1]), "Last line");
    require(![peer validRange:NSMakeRange(1, NSUIntegerMax)], "Overflowing range");
}

typedef NSRect (*Lookup)(const TextCell *, NSUInteger, NSRange);

static double measure(Lookup lookup, const TextCell *cells, NSUInteger count) {
    enum { Iterations = 512 };
    volatile double sum = 0;
    uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    for (NSUInteger i = 0; i < Iterations; ++i) {
        NSRange query = NSMakeRange(count - 3 - i % 64, 3);
        sum += NSMaxX(lookup(cells, count, query));
    }
    uint64_t elapsed = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;
    require(sum > 0, "Empty timing result");
    return (double)elapsed / Iterations;
}

int main(void) {
    @autoreleasepool {
        NSUInteger cases = checkRanges();
        checkIndices();
        enum { Count = 32768 };
        TextCell *cells = calloc(Count, sizeof(*cells));
        require(cells != NULL, "Allocation failed");
        for (NSUInteger i = 0; i < Count; ++i)
            cells[i] = (TextCell){{i, 1}, {{i % 128, i / 128}, {1, 1}}, i % 128};
        double before = measure(linear, cells, Count);
        double after = measure(textCellFrame, cells, Count);
        printf("%lu exact comparisons. Last 64 positions of %d cells, three units per query. "
               "Cached linear %.1f ns, indexed %.1f ns.\n", cases, Count, before, after);
        free(cells);
    }
    return 0;
}
