#import "../focus_access.h"

// Keep these layouts in sync with editor/mac.rs. Ranges are UTF-16.
// Cell frames are in GPUI points with a top-left origin in the host view.
typedef NS_ENUM(uint8_t, TextRole) {
    Search, Scope, Completion, Plain, Document, Secure
};

typedef struct {
    NSRange range;
    NSRect frame;
    double leading;
} TextCell;

// Geometry::read in mac.rs emits non-overlapping UTF-16 ranges in
// logical order. Clipping leaves gaps and RTL can reverse the x positions.
// The final caret can be a zero-length cell exactly at the requested index.
static NSRect textCellFrame(const TextCell *cells, NSUInteger count, NSRange range) {
    NSUInteger lo = 0, hi = count;
    while (lo < hi) {
        NSUInteger mid = lo + (hi - lo) / 2;
        NSRange cell = cells[mid].range;
        if (cell.location < range.location && NSMaxRange(cell) <= range.location) lo = mid + 1;
        else hi = mid;
    }
    if (!range.length) {
        if (lo == count || cells[lo].range.location > range.location) return NSZeroRect;
        NSRect frame = cells[lo].frame;
        frame.origin.x = cells[lo].leading;
        frame.size.width = 1;
        return frame;
    }
    NSRect frame = NSZeroRect;
    NSUInteger end = NSMaxRange(range);
    for (; lo < count && cells[lo].range.location < end; ++lo) {
        if (cells[lo].range.length) frame = NSUnionRect(frame, cells[lo].frame);
    }
    return frame;
}

typedef struct {
    double x, y, width, height;
    size_t start, end;
    TextRole kind;
    bool selected, focused;
    const NSRange *lines;
    size_t lineCount;
    const TextCell *cells;
    size_t cellCount;
    size_t insertionLine;
    NSRect caret;
} TextState;

// At soft wraps or direction changes the live caret carries the affinity
// chosen by the editor, even when no glyph at that offset is visible.
static NSRect textRangeFrame(const TextState *state, NSData *data, NSRange range) {
    if (!range.length && range.location == state->start && state->start == state->end)
        return state->caret;
    return textCellFrame(data.bytes, data.length / sizeof(TextCell), range);
}

typedef void (*TextAction)(void *, uint8_t, const uint8_t *, size_t, size_t);

@interface GlassTextPeer : GPGFocusPeer
@property(nonatomic) void *context;
@property(nonatomic) TextAction action;
@property(nonatomic) TextState snapshot;
@property(nonatomic, copy) NSString *name;
@property(nonatomic, copy) NSString *text;
@property(nonatomic, strong) NSData *lines;
@property(nonatomic, strong) NSData *cells;
@end

@implementation GlassTextPeer
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole {
    switch (self.snapshot.kind) {
        case Scope: return NSAccessibilityRadioButtonRole;
        case Completion: return NSAccessibilityRowRole;
        case Document: return NSAccessibilityTextAreaRole;
        default: return NSAccessibilityTextFieldRole;
    }
}
- (NSString *)accessibilitySubrole {
    if (self.snapshot.kind == Secure) return NSAccessibilitySecureTextFieldSubrole;
    return self.snapshot.kind == Search ? NSAccessibilitySearchFieldSubrole : nil;
}
- (BOOL)hasText {
    TextRole role = self.snapshot.kind;
    return role == Search || role == Plain || role == Document;
}
- (NSString *)accessibilityLabel { return self.name; }
- (BOOL)isAccessibilityEnabled { return YES; }
- (BOOL)isAccessibilitySelected { return self.snapshot.selected; }
- (id)accessibilityValue {
    if (self.hasText) return self.text;
    return self.snapshot.kind == Scope ? @(self.snapshot.selected) : nil;
}
- (NSInteger)accessibilityNumberOfCharacters { return self.text.length; }
- (NSRange)accessibilitySelectedTextRange {
    return NSMakeRange(self.snapshot.start, self.snapshot.end - self.snapshot.start);
}
- (NSString *)accessibilitySelectedText {
    return [self accessibilityStringForRange:self.accessibilitySelectedTextRange];
}
- (BOOL)validRange:(NSRange)range {
    return self.hasText && range.location <= self.text.length &&
        range.length <= self.text.length - range.location;
}
- (NSString *)accessibilityStringForRange:(NSRange)range {
    return [self validRange:range] ? [self.text substringWithRange:range] : nil;
}
- (NSRange)accessibilityRangeForIndex:(NSInteger)index {
    if (!self.hasText || index < 0) return NSMakeRange(NSNotFound, 0);
    NSUInteger offset = (NSUInteger)index;
    NSString *text = self.text;
    NSUInteger length = text.length;
    if (offset > length) return NSMakeRange(NSNotFound, 0);
    if (offset == length) return NSMakeRange(offset, 0);
    return [text rangeOfComposedCharacterSequenceAtIndex:offset];
}
- (NSInteger)accessibilityLineForIndex:(NSInteger)index {
    if (!self.hasText || index < 0 || (NSUInteger)index > self.text.length) return NSNotFound;
    const NSRange *lines = self.lines.bytes;
    NSUInteger count = self.lines.length / sizeof(NSRange);
    if (!count) return 0;
    NSUInteger lo = 0, hi = count;
    while (lo + 1 < hi) {
        NSUInteger mid = lo + (hi - lo) / 2;
        if (lines[mid].location <= (NSUInteger)index) lo = mid;
        else hi = mid;
    }
    return lo;
}
- (NSRange)accessibilityRangeForLine:(NSInteger)line {
    if (line == 0 && self.hasText && !self.lines.length) return NSMakeRange(0, self.text.length);
    if (line < 0 || (NSUInteger)line >= self.lines.length / sizeof(NSRange))
        return NSMakeRange(NSNotFound, 0);
    return ((const NSRange *)self.lines.bytes)[line];
}
- (NSInteger)accessibilityInsertionPointLineNumber {
    return self.hasText ? self.snapshot.insertionLine : NSNotFound;
}
- (NSRange)accessibilityVisibleCharacterRange {
    const TextCell *cells = self.cells.bytes;
    NSUInteger count = self.cells.length / sizeof(TextCell);
    if (!count) return NSMakeRange(0, 0);
    NSUInteger start = cells[0].range.location;
    return NSMakeRange(start, NSMaxRange(cells[count-1].range) - start);
}
- (NSRect)accessibilityFrameForRange:(NSRange)range {
    if (![self validRange:range] || self.hidden || !self.window) return NSZeroRect;
    NSRect frame = textRangeFrame(&_snapshot, _cells, range);
    if (NSIsEmptyRect(frame)) return NSZeroRect;
    NSView *host = self.superview;
    if (!host.isFlipped) frame.origin.y = NSHeight(host.bounds) - NSMaxY(frame);
    return [self.window convertRectToScreen:[host convertRect:frame toView:nil]];
}
- (NSRange)accessibilityRangeForPosition:(NSPoint)point {
    NSView *host = self.superview;
    if (self.hidden || !self.window) return NSMakeRange(NSNotFound, 0);
    NSPoint local = [host convertPoint:[self.window convertPointFromScreen:point] fromView:nil];
    if (!host.isFlipped) local.y = NSHeight(host.bounds) - local.y;
    NSData *data = self.cells;
    const TextCell *cells = data.bytes;
    NSUInteger count = data.length / sizeof(TextCell);
    for (NSUInteger i = 0; i < count; ++i) {
        if (NSPointInRect(local, cells[i].frame)) return cells[i].range;
    }
    return NSMakeRange(NSNotFound, 0);
}
- (void)setAccessibilityFocused:(BOOL)focused {
    if (!focused || !self.action || self.hidden) return;
    glass_request_accessibility_display(self);
    self.action(self.context, 0, NULL, 0, 0);
}
- (BOOL)accessibilityPerformPress {
    if (!self.action || self.hidden) return NO;
    glass_request_accessibility_display(self);
    self.action(self.context, 1, NULL, 0, 0);
    return YES;
}
- (void)setAccessibilityValue:(id)value {
    if (!self.hasText || !self.action || self.hidden || ![value isKindOfClass:NSString.class]) return;
    glass_request_accessibility_display(self);
    self.action(self.context, 2, (const uint8_t *)[value UTF8String],
                [value lengthOfBytesUsingEncoding:NSUTF8StringEncoding], 0);
}
- (void)setAccessibilitySelectedText:(NSString *)value {
    if (!self.hasText || !self.action || self.hidden || ![value isKindOfClass:NSString.class]) return;
    glass_request_accessibility_display(self);
    self.action(self.context, 4, (const uint8_t *)value.UTF8String,
                [value lengthOfBytesUsingEncoding:NSUTF8StringEncoding], 0);
}
- (void)setAccessibilitySelectedTextRange:(NSRange)range {
    if (![self validRange:range] || !self.action || self.hidden) return;
    glass_request_accessibility_display(self);
    self.action(self.context, 3, NULL, range.location, NSMaxRange(range));
}
@end

void *glass_text_new(void *host, void *context, TextAction action) {
    GlassTextPeer *view = [[GlassTextPeer alloc] initWithFrame:NSZeroRect];
    view.context = context;
    view.action = action;
    [(__bridge NSView *)host addSubview:view];
    return (__bridge_retained void *)view;
}

void glass_text_update(void *handle, const TextState *state,
                         const uint8_t *name, size_t length, const uint8_t *text, size_t bytes) {
    GlassTextPeer *view = (__bridge GlassTextPeer *)handle;
    TextState old = view.snapshot;
    NSString *value = [[NSString alloc] initWithBytes:text length:bytes encoding:NSUTF8StringEncoding];
    BOOL changed = ![view.text isEqualToString:value] || old.selected != state->selected;
    view.name = [[NSString alloc] initWithBytes:name length:length encoding:NSUTF8StringEncoding];
    // Rust owns the buffers only for this call. The view keeps a complete
    // copy before posting notifications, which can trigger synchronous reads.
    view.lines = [NSData dataWithBytes:state->lines length:state->lineCount * sizeof(NSRange)];
    view.cells = [NSData dataWithBytes:state->cells length:state->cellCount * sizeof(TextCell)];
    TextState snapshot = *state;
    snapshot.lines = NULL;
    snapshot.cells = NULL;
    view.snapshot = snapshot;
    view.text = value;
    NSView *host = view.superview;
    NSRect frame = NSMakeRect(state->x, state->y, MAX(state->width, 0), MAX(state->height, 0));
    if (!host.isFlipped) frame.origin.y = NSHeight(host.bounds) - NSMaxY(frame);
    view.hidden = NSIsEmptyRect(frame);
    if (!NSEqualRects(frame, view.frame)) view.frame = frame;
    [view updateKeyboardFocus:state->focused];
    if (view.hidden) return;
    if (changed) NSAccessibilityPostNotification(view, NSAccessibilityValueChangedNotification);
    if (view.hasText && (old.start != state->start || old.end != state->end))
        NSAccessibilityPostNotification(view, NSAccessibilitySelectedTextChangedNotification);
}

void glass_text_drop(void *handle) {
    GlassTextPeer *view = (__bridge_transfer GlassTextPeer *)handle;
    view.action = NULL;
    [view removeFromSuperview];
}
