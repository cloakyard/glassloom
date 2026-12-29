#import "focus_access.h"

// Keep this layout in sync with outline_access.rs. The strings are borrowed
// for the duration of one update. No node retains a Rust pointer.
typedef struct {
    NSRect bounds;
    const uint8_t *text;
    NSUInteger length, row, source, index, level, badge;
    uint8_t kind;
    bool selected, focused, branch, expanded, menu, sortable;
} OutlineRecord;
enum { Column = 1, Cell, Row, Heading };
enum { Focus, SelectRow, SortColumn, ExpandRow, CollapseRow, ShowMenu, RevealRow };
typedef void (*OutlineAction)(void *, uint8_t, NSUInteger, NSUInteger, double, double);

typedef bool (*OutlineFetch)(void *, void *, NSUInteger, NSUInteger, bool);

@class GlassOutlineNode;
@interface GlassOutline : NSView
@property(nonatomic) void *context;
@property(nonatomic) OutlineAction action;
@property(nonatomic) OutlineFetch fetch;
// The AX server only holds a weak reference on behalf of a remote process.
// Keep recently returned elements alive independently of the view hierarchy.
@property(nonatomic, strong) NSMutableOrderedSet<GlassOutlineNode *> *recent;
@property(nonatomic, strong) NSMapTable<NSNumber *, GlassOutlineNode *> *byIndex;
@property(nonatomic) NSPoint origin;
@property(nonatomic) NSInteger count;
@property(nonatomic) BOOL active;
@property(nonatomic, copy) NSArray<GlassOutlineNode *> *painted;
@property(nonatomic, copy) NSArray<GlassOutlineNode *> *rows;
// Pairs of (display index, stable ID). Moving a selected row or replacing
// it at the same index can both require a selection notification.
@property(nonatomic, copy) NSData *selection;
@property(nonatomic, copy) NSArray<GlassOutlineNode *> *columns;
@property(nonatomic, weak) GlassOutlineNode *cursor;
@end

// A row's identity must not depend on joining or leaving the window's
// subview list. AppKit also returns an AX error for a legacy scroll action
// on an NSView even after calling its handler (see the AppKit navigation study).
@interface GlassOutlineNode : NSAccessibilityElement
@property(nonatomic, weak) GlassOutlineNode *parentRow;
@property(nonatomic, copy) NSArray<GlassOutlineNode *> *cells;
@property(nonatomic, weak) GlassOutline *outline;
@property(nonatomic) OutlineRecord record;
@property(nonatomic, copy) NSString *text;
@end

@implementation GlassOutlineNode
- (BOOL)isAccessibilityElement {
    return self.outline && !self.outline.hidden;
}
- (id)accessibilityParent {
    return _record.kind == Cell ? (id)self.parentRow : self.outline;
}
- (NSArray *)accessibilityChildren { return self.cells ?: @[]; }
- (NSRect)accessibilityFrame {
    GlassOutline *tree = self.outline;
    if (!tree.window || NSIsEmptyRect(_record.bounds)) return NSZeroRect;
    NSRect rect = NSOffsetRect(_record.bounds, -tree.origin.x, -tree.origin.y);
    return [tree.window convertRectToScreen:[tree convertRect:rect toView:nil]];
}
- (BOOL)isAccessibilityEnabled { return self.isAccessibilityElement && self.outline.action != NULL; }
- (NSString *)accessibilityRole {
    switch (_record.kind) {
        case Column: return NSAccessibilityColumnRole;
        case Cell: return NSAccessibilityCellRole;
        case Row: return NSAccessibilityRowRole;
        default: return @"AXHeading";
    }
}
- (NSString *)accessibilityLabel { return self.text; }
- (id)accessibilityValue {
    if (_record.kind == Cell) return self.text;
    // Keep the row name stable while the unread count changes.
    return _record.kind == Row && _record.badge ? @(_record.badge) : nil;
}
- (NSInteger)accessibilityIndex { return _record.index; }
- (NSInteger)accessibilityDisclosureLevel { return _record.level; }
- (BOOL)isAccessibilityDisclosed { return _record.expanded; }
- (BOOL)isAccessibilityExpanded { return _record.expanded; }
- (BOOL)isAccessibilitySelected { return _record.selected; }
- (BOOL)isAccessibilityFocused { return !NSIsEmptyRect(_record.bounds) && self.outline.active && _record.focused; }
- (BOOL)send:(uint8_t)event {
    GlassOutline *outline = self.outline;
    if (!self.isAccessibilityElement || !outline.action) return NO;
    glass_request_accessibility_display(outline);
    outline.action(outline.context, event, _record.kind == Column ? _record.source : _record.row, _record.index,
                   NSMidX(_record.bounds), NSMidY(_record.bounds));
    return YES;
}
- (BOOL)accessibilityPerformPress {
    if (_record.kind == Row) return [self send:SelectRow];
    return _record.sortable && [self send:SortColumn];
}
- (BOOL)accessibilityPerformShowMenu { return _record.menu && [self send:ShowMenu]; }
- (void)setAccessibilityFocused:(BOOL)focused {
    if (focused && _record.kind == Row && !self.isAccessibilityFocused)
        [self send:_record.selected && !NSIsEmptyRect(_record.bounds) ? Focus : SelectRow];
}
- (void)setAccessibilitySelected:(BOOL)selected {
    if (selected && _record.kind == Row && (!_record.selected || NSIsEmptyRect(_record.bounds))) [self send:SelectRow];
}
- (void)setAccessibilityDisclosed:(BOOL)value {
    if (_record.branch && value != _record.expanded) [self send:value ? ExpandRow : CollapseRow];
}
- (void)setAccessibilityExpanded:(BOOL)value { [self setAccessibilityDisclosed:value]; }
// AppKit exposes AXScrollToVisible as an action name, without a
// corresponding method on the modern NSAccessibility protocol.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
- (NSArray *)accessibilityActionNames {
    if (_record.kind == Row) {
        return _record.menu ? @[NSAccessibilityScrollToVisibleAction, NSAccessibilityShowMenuAction, NSAccessibilityPressAction]
                            : @[NSAccessibilityScrollToVisibleAction, NSAccessibilityPressAction];
    }
    return _record.sortable ? @[NSAccessibilityPressAction] : @[];
}
- (void)accessibilityPerformAction:(NSString *)action {
    if (_record.kind == Row && [action isEqual:NSAccessibilityScrollToVisibleAction]) [self send:RevealRow];
    else if ([action isEqual:NSAccessibilityPressAction]) [self accessibilityPerformPress];
    else if ([action isEqual:NSAccessibilityShowMenuAction]) [self accessibilityPerformShowMenu];
}
#pragma clang diagnostic pop
- (BOOL)isAccessibilitySelectorAllowed:(SEL)selector {
    if (selector == @selector(accessibilityPerformPress)) return _record.kind == Row || _record.sortable;
    if (selector == @selector(accessibilityPerformShowMenu)) return _record.menu;
    if (selector == @selector(setAccessibilityDisclosed:) || selector == @selector(setAccessibilityExpanded:))
        return _record.branch;
    if (selector == @selector(setAccessibilitySelected:) || selector == @selector(setAccessibilityFocused:))
        return _record.kind == Row;
    return [super isAccessibilitySelectorAllowed:selector];
}
@end

@implementation GlassOutline
- (BOOL)isFlipped { return YES; }
- (NSView *)hitTest:(NSPoint)p { return nil; }
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (BOOL)isAccessibilityEnabled { return self.isAccessibilityElement && self.action != NULL; }
- (NSString *)accessibilityRole { return NSAccessibilityOutlineRole; }
// Keep a small working set across individual row requests. A client
// requesting a larger page needs the entire page to survive the reply.
- (NSArray *)remember:(NSArray<GlassOutlineNode *> *)page {
    const NSUInteger capacity = 128;
    if (page.count >= capacity) {
        self.recent = [NSMutableOrderedSet orderedSetWithArray:page];
    } else {
        for (GlassOutlineNode *node in page) {
            [self.recent removeObject:node];
            [self.recent addObject:node];
        }
        if (self.recent.count > capacity)
            [self.recent removeObjectsInRange:NSMakeRange(0, self.recent.count - capacity)];
    }
    return page;
}
// A range query should never materialize the rest of a large outline.
- (NSArray *)rowsFrom:(NSUInteger)start limit:(NSUInteger)limit {
    if (!self.fetch || start >= (NSUInteger)self.count) return @[];
    NSUInteger end = start + MIN(limit, (NSUInteger)self.count - start);
    NSMutableArray *result = [NSMutableArray arrayWithCapacity:end - start];
    for (NSUInteger i = start; i < end; i++) {
        GlassOutlineNode *node = [self.byIndex objectForKey:@(i)];
        if (!node) {
            node = [GlassOutlineNode new];
            if (!self.fetch(self.context, (__bridge void *)node, i, 0, false)) break;
            node.outline = self;
            [self.byIndex setObject:node forKey:@(i)];
        }
        [result addObject:node];
    }
    return [self remember:result];
}
- (NSArray *)accessibilityRows { return [self rowsFrom:0 limit:self.count]; }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
- (NSUInteger)accessibilityArrayAttributeCount:(NSString *)name {
    if ([name isEqual:NSAccessibilityRowsAttribute]) return self.count;
    return [super accessibilityArrayAttributeCount:name];
}
- (NSArray *)accessibilityArrayAttributeValues:(NSString *)name index:(NSUInteger)index maxCount:(NSUInteger)count {
    if ([name isEqual:NSAccessibilityRowsAttribute]) return [self rowsFrom:index limit:count];
    return [super accessibilityArrayAttributeValues:name index:index maxCount:count];
}
#pragma clang diagnostic pop
- (NSArray *)accessibilityChildren { return self.painted; }
- (NSArray *)accessibilityVisibleRows { return [self remember:self.rows]; }
- (NSArray *)accessibilityColumns { return self.columns; }
- (NSInteger)accessibilityRowCount { return self.count; }
- (NSInteger)accessibilityColumnCount { return self.columns.count; }
- (NSArray *)accessibilitySelectedRows {
    NSMutableArray *selected = [NSMutableArray array];
    const NSUInteger (*pairs)[2] = self.selection.bytes;
    for (NSUInteger i = 0; i < self.selection.length / sizeof(*pairs); i++)
        [selected addObjectsFromArray:[self rowsFrom:pairs[i][0] limit:1]];
    return [self remember:selected];
}
- (BOOL)isAccessibilityFocused { return self.active && !self.cursor; }
- (id)glassloomFocusedElement {
    return self.active && !self.hidden ? ((id)self.cursor ?: self) : nil;
}
- (void)setAccessibilityFocused:(BOOL)focused {
    if (!focused || self.hidden || self.active || !self.action) return;
    glass_request_accessibility_display(self);
    self.action(self.context, Focus, 0, 0, 0, 0);
}
@end

void *glass_outline_new(void *host, void *context, OutlineAction action, OutlineFetch fetch) {
    GlassOutline *outline = [[GlassOutline alloc] initWithFrame:NSZeroRect];
    outline.recent = [NSMutableOrderedSet orderedSet];
    outline.context = context;
    outline.action = action;
    outline.fetch = fetch;
    [(__bridge NSView *)host addSubview:outline];
    return (__bridge_retained void *)outline;
}

static NSString *string(const uint8_t *text, NSUInteger length) {
    return [[NSString alloc] initWithBytes:text length:length encoding:NSUTF8StringEncoding];
}

void glass_outline_describe(void *ptr, const OutlineRecord *record) {
    GlassOutlineNode *node = (__bridge GlassOutlineNode *)ptr;
    NSString *text = string(record->text, record->length);
    if (![node.text isEqual:text]) node.text = text;
    OutlineRecord copy = *record;
    copy.text = NULL;
    node.record = copy;
}

// Index is the display position, never the identity of a row or column.
// Cells are scoped by their parent, so they too survive column hiding.
static NSNumber *key(OutlineRecord item) {
    switch (item.kind) {
        case Row: return @(item.row);
        case Heading: return @(item.index);
        default: return @(item.source);
    }
}

void glass_outline_update(void *ptr, const uint8_t *name, NSUInteger length, NSRect bounds,
                          NSUInteger count, bool focused, const OutlineRecord *items, NSUInteger n,
                          const NSUInteger (*selected)[2], NSUInteger nSelected, bool reuseSelection) {
    GlassOutline *tree = (__bridge GlassOutline *)ptr;
    NSView *host = tree.superview;
    tree.origin = bounds.origin;
    NSRect frame = bounds;
    if (!host.isFlipped) frame.origin.y = NSHeight(host.bounds) - NSMaxY(bounds);
    tree.hidden = NSIsEmptyRect(bounds);
    if (!NSEqualRects(frame, tree.frame)) tree.frame = frame;
    NSString *label = string(name, length);
    if (![tree.accessibilityLabel isEqual:label]) tree.accessibilityLabel = label;

    NSData *selection = tree.selection;
    id oldFocus = tree.active ? ((id)tree.cursor ?: tree) : nil;
    NSMutableDictionary *old[5] = {nil, [NSMutableDictionary new], nil,
                                    [NSMutableDictionary new], [NSMutableDictionary new]};
    for (GlassOutlineNode *node in tree.painted) old[node.record.kind][key(node.record)] = node;
    for (GlassOutlineNode *node in tree.byIndex.objectEnumerator) old[Row][@(node.record.row)] = node;
    NSMapTable *byIndex = [NSMapTable strongToWeakObjectsMapTable];
    NSMutableArray *children = [NSMutableArray array], *rows = [NSMutableArray array], *columns = [NSMutableArray array];
    NSMutableDictionary<NSNumber *, GlassOutlineNode *> *parents = [NSMutableDictionary dictionary];
    NSMutableDictionary *cells = [NSMutableDictionary dictionary];
    NSMutableDictionary *oldCells = [NSMutableDictionary dictionary];
    NSMutableArray<GlassOutlineNode *> *badgeChanges = nil, *disclosures = nil;
    tree.cursor = nil;
    tree.active = focused && !tree.hidden;
    // Cell canvases can paint before their row canvas. Attach in two passes.
    for (int pass = 0; pass < 2; pass++) {
        for (NSUInteger i = 0; i < n; i++) {
            OutlineRecord item = items[i];
            if ((item.kind == Cell) != (pass == 1)) continue;
            GlassOutlineNode *node = nil;
            if (item.kind == Cell) {
                GlassOutlineNode *parent = parents[@(item.row)];
                if (!parent) continue;
                node = oldCells[@(item.row)][@(item.source)];
            } else {
                node = old[item.kind][key(item)];
                [old[item.kind] removeObjectForKey:key(item)];
            }
            // Notify only retained rows and only after the new projection is
            // installed. An accessibility client may read children immediately.
            if (node && item.kind == Row) {
                if (node.record.badge != item.badge) {
                    if (!badgeChanges) badgeChanges = [NSMutableArray array];
                    [badgeChanges addObject:node];
                }
                if (item.branch && node.record.expanded != item.expanded) {
                    if (!disclosures) disclosures = [NSMutableArray array];
                    [disclosures addObject:node];
                }
            }
            if (!node) node = [GlassOutlineNode new];
            node.outline = tree;
            glass_outline_describe((__bridge void *)node, &item);
            if (item.kind == Cell) {
                node.parentRow = parents[@(item.row)];
                [cells[@(item.row)] addObject:node];
            } else {
                [children addObject:node];
                if (item.kind == Column) {
                    [columns addObject:node];
                    if (item.focused) tree.cursor = node;
                }
                if (item.kind == Row) {
                    [byIndex setObject:node forKey:@(item.index)];
                    [rows addObject:node];
                    parents[@(item.row)] = node;
                    cells[@(item.row)] = [NSMutableArray array];
                    if (node.cells.count) {
                        NSMutableDictionary *byColumn = [NSMutableDictionary dictionary];
                        for (GlassOutlineNode *cell in node.cells) {
                            cell.outline = nil;
                            byColumn[@(cell.record.source)] = cell;
                        }
                        oldCells[@(item.row)] = byColumn;
                    }
                    if (item.focused) tree.cursor = node;
                }
            }
        }
    }
    for (GlassOutlineNode *row in rows) row.cells = cells[@(row.record.row)];
    for (int kind = 1; kind <= Heading; kind++) {
        for (GlassOutlineNode *gone in old[kind].allValues) {
            for (GlassOutlineNode *cell in gone.cells) cell.outline = nil;
            if (kind == Row && tree.fetch(tree.context, (__bridge void *)gone,
                                         gone.record.index, gone.record.row, true)) {
                gone.cells = nil;
                [byIndex setObject:gone forKey:@(gone.record.index)];
            } else {
                gone.outline = nil;
                if (kind == Row) [tree.recent removeObject:gone];
            }
        }
    }
    BOOL changed = ![tree.painted isEqualToArray:children] || tree.count != (NSInteger)count;
    tree.count = count;
    // Retain the immutable index/ID pairs across geometry-only redraws.
    // Empty replacement and reuse are distinct operations.
    if (!reuseSelection)
        tree.selection = [NSData dataWithBytes:selected length:nSelected * sizeof(*selected)];
    tree.byIndex = byIndex;
    tree.rows = rows;
    tree.columns = columns;
    tree.painted = children;
    if (changed) NSAccessibilityPostNotification(tree, NSAccessibilityLayoutChangedNotification);
    for (GlassOutlineNode *node in disclosures)
        NSAccessibilityPostNotification(node, node.record.expanded
            ? NSAccessibilityRowExpandedNotification : NSAccessibilityRowCollapsedNotification);
    for (GlassOutlineNode *node in badgeChanges)
        NSAccessibilityPostNotification(node, NSAccessibilityValueChangedNotification);
    if (!reuseSelection && ![selection isEqualToData:tree.selection])
        NSAccessibilityPostNotification(tree, NSAccessibilitySelectedRowsChangedNotification);
    id nextFocus = tree.active ? ((id)tree.cursor ?: tree) : nil;
    if (nextFocus && nextFocus != oldFocus)
        NSAccessibilityPostNotification(nextFocus, NSAccessibilityFocusedUIElementChangedNotification);
}

void glass_outline_drop(void *ptr) {
    GlassOutline *tree = (__bridge_transfer GlassOutline *)ptr;
    tree.action = NULL;
    tree.fetch = NULL;
    tree.context = NULL;
    tree.hidden = YES;
    [tree removeFromSuperview];
}
