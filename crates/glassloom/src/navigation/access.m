#import "../focus_access.h"

// Matches Tab in access.rs. Strings are borrowed only during glass_tabs_update.
typedef struct {
    NSRect bounds;
    const uint8_t *name;
    NSUInteger length, previous;
} GlassTabRecord;
typedef bool (*GlassTabPress)(void *, NSUInteger);

@class GlassFlatTab;
@interface GlassFlatTabGroup : NSView
@property(nonatomic) void *context;
@property(nonatomic) GlassTabPress press;
@property(nonatomic) BOOL barFocused;
@property(nonatomic, weak) GlassFlatTab *selection;
@end

@interface GlassFlatTab : NSView
@property(nonatomic) NSUInteger index;
@end

@implementation GlassFlatTabGroup
- (BOOL)isFlipped { return YES; }
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityElement { return self.press && self.window && !self.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilityTabGroupRole; }
- (NSArray *)accessibilityTabs {
    if (!self.isAccessibilityElement) return @[];
    NSMutableArray *tabs = [NSMutableArray array];
    for (NSView *tab in self.subviews) if (!tab.hidden) [tabs addObject:tab];
    return tabs;
}
- (NSArray *)accessibilityChildren { return self.accessibilityTabs; }
- (NSArray *)accessibilitySelectedChildren {
    GlassFlatTab *tab = self.selection;
    return tab.isAccessibilityElement ? @[tab] : @[];
}
// The group spans the page, but the page's own controls remain GPUI peers.
- (id)accessibilityHitTest:(NSPoint)point {
    for (GlassFlatTab *tab in self.accessibilityTabs)
        if (NSPointInRect(point, tab.accessibilityFrame)) return tab;
    return nil;
}
@end

@implementation GlassFlatTab
- (GlassFlatTabGroup *)group { return (GlassFlatTabGroup *)self.superview; }
- (BOOL)isAccessibilityElement { return !self.hidden && self.group.isAccessibilityElement; }
- (NSString *)accessibilityRole { return NSAccessibilityRadioButtonRole; }
- (BOOL)isAccessibilityEnabled { return self.isAccessibilityElement; }
- (BOOL)isAccessibilityFocused { return self.group.barFocused && self.isAccessibilitySelected; }
- (BOOL)isAccessibilitySelected { return self.group.selection == self; }
- (id)accessibilityValue { return @(self.isAccessibilitySelected); }
- (BOOL)accessibilityPerformPress {
    GlassFlatTabGroup *group = self.group;
    if (!self.isAccessibilityElement || !group.press) return NO;
    glass_request_accessibility_display(group);
    return group.press(group.context, self.index);
}
@end

void *glass_tabs_new(void *host, void *context, GlassTabPress press) {
    GlassFlatTabGroup *group = [[GlassFlatTabGroup alloc] initWithFrame:NSZeroRect];
    group.context = context;
    group.press = press;
    [(__bridge NSView *)host addSubview:group];
    return (__bridge_retained void *)group;
}

void glass_tabs_update(void *ptr, NSRect visible, const GlassTabRecord *tabs,
                       NSUInteger count, NSUInteger selected, const uint8_t *title,
                       NSUInteger titleLength, bool focused) {
    GlassFlatTabGroup *group = (__bridge GlassFlatTabGroup *)ptr;
    group.barFocused = focused;
    if (titleLength)
        group.accessibilityLabel = [[NSString alloc] initWithBytes:title length:titleLength
                                                          encoding:NSUTF8StringEncoding];
    else if (group.accessibilityLabel)
        group.accessibilityLabel = nil;
    NSRect frame = visible;
    group.hidden = NSIsEmptyRect(frame);
    if (group.hidden) frame = NSZeroRect;
    else if (!group.superview.isFlipped)
        frame.origin.y = NSHeight(group.superview.bounds) - NSMaxY(frame);
    if (!NSEqualRects(group.frame, frame)) group.frame = frame;

    // Keep a retained AX element bound to its original key, including when
    // several tabs share a label. Detached children cannot invoke a new key.
    NSArray *prior = group.subviews;
    GlassFlatTab *oldSelection = group.selection;
    BOOL changed = prior.count != count;
    for (NSUInteger i = 0; i < count && !changed; ++i) changed = tabs[i].previous != i;
    if (changed) {
        NSMutableArray *next = [NSMutableArray arrayWithCapacity:count];
        for (NSUInteger i = 0; i < count; ++i) {
            NSUInteger old = tabs[i].previous;
            [next addObject:old < prior.count ? prior[old] : [[GlassFlatTab alloc] initWithFrame:NSZeroRect]];
        }
        group.subviews = next;
    }
    NSArray *children = group.subviews;
    group.selection = selected < count ? children[selected] : nil;
    for (NSUInteger i = 0; i < count; ++i) {
        GlassFlatTab *tab = children[i];
        tab.index = i;
        NSString *name = [[NSString alloc] initWithBytes:tabs[i].name length:tabs[i].length
                                                encoding:NSUTF8StringEncoding];
        if (![tab.accessibilityLabel isEqualToString:name]) tab.accessibilityLabel = name;
        NSRect clipped = NSIntersectionRect(tabs[i].bounds, visible);
        tab.hidden = NSIsEmptyRect(clipped);
        NSRect cell = tab.hidden ? NSZeroRect : NSOffsetRect(clipped, -NSMinX(visible), -NSMinY(visible));
        if (!NSEqualRects(tab.frame, cell)) tab.frame = cell;
    }
    if (group.hidden || !prior.count) return;
    if (changed) NSAccessibilityPostNotification(group, NSAccessibilityLayoutChangedNotification);
    if (oldSelection != group.selection) {
        NSAccessibilityPostNotification(group, NSAccessibilitySelectedChildrenChangedNotification);
        if (oldSelection.isAccessibilityElement)
            NSAccessibilityPostNotification(oldSelection, NSAccessibilityValueChangedNotification);
        if (group.selection.isAccessibilityElement)
            NSAccessibilityPostNotification(group.selection, NSAccessibilityValueChangedNotification);
    }
}

void glass_tabs_drop(void *ptr) {
    GlassFlatTabGroup *group = (__bridge_transfer GlassFlatTabGroup *)ptr;
    group.press = NULL;
    group.context = NULL;
    [group removeFromSuperview];
}
