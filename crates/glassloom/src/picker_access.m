#import "focus_access.h"

typedef void (*PickerAction)(void *, NSUInteger);
@interface GPGPickerGroup : GPGFocusPeer
@property(nonatomic) void *context;
@property(nonatomic) PickerAction action;
@property(nonatomic) NSUInteger selected;
@property(nonatomic) BOOL enabled;
@property(nonatomic) BOOL selectionChanged;
@end

@interface GPGPickerChoice : NSView
@property(nonatomic) NSUInteger index;
@property(nonatomic) BOOL enabled;
@end

@implementation GPGPickerGroup
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilityRadioGroupRole; }
- (BOOL)isAccessibilityEnabled { return self.enabled; }
- (void)setAccessibilityFocused:(BOOL)value {
    if (!value || !self.enabled || self.hidden || !self.action) return;
    glass_request_accessibility_display(self);
    self.action(self.context, NSUIntegerMax);
}
@end

@implementation GPGPickerChoice
- (GPGPickerGroup *)group { return (GPGPickerGroup *)self.superview; }
- (BOOL)isAccessibilityElement { return !self.hidden && self.group && !self.group.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilityRadioButtonRole; }
- (id)accessibilityValue { return @(self.group.selected == self.index); }
- (BOOL)isAccessibilityEnabled { return self.enabled && self.group.enabled; }
- (BOOL)isAccessibilityFocused { return self.group.glassloomFocusedElement == self; }
- (BOOL)accessibilityPerformPress {
    GPGPickerGroup *group = self.group;
    if (!self.isAccessibilityElement || !self.isAccessibilityEnabled || !group.action) return NO;
    if (group.selected != self.index) {
        glass_request_accessibility_display(group);
        group.action(group.context, self.index);
    }
    return YES;
}
@end

// Resolve dynamic AppKit colors for this window, including an explicitly dark capture.
uint32_t gpg_picker_color(bool dark, bool ring) {
    NSAppearance *appearance = [NSAppearance appearanceNamed:dark ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
    __block uint32_t rgba = 0;
    [appearance performAsCurrentDrawingAppearance:^{
        NSColor *color = [(ring ? NSColor.keyboardFocusIndicatorColor : NSColor.controlAccentColor)
                            colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
        rgba = ((uint32_t)lround(color.redComponent * 255) << 24)
             | ((uint32_t)lround(color.greenComponent * 255) << 16)
             | ((uint32_t)lround(color.blueComponent * 255) << 8)
             | (uint32_t)lround(color.alphaComponent * 255);
    }];
    return rgba;
}

bool gpg_picker_pointer_takes_focus(void) { return NSApp.isFullKeyboardAccessEnabled; }

void *gpg_picker_new(void *host, void *context, PickerAction action) {
    GPGPickerGroup *group = [[GPGPickerGroup alloc] initWithFrame:NSZeroRect];
    group.context = context;
    group.action = action;
    [(__bridge NSView *)host addSubview:group];
    return (__bridge_retained void *)group;
}

static void setLabel(NSView *view, const uint8_t *bytes, size_t len) {
    NSString *name = [[NSString alloc] initWithBytes:bytes length:len encoding:NSUTF8StringEncoding];
    if (![view.accessibilityLabel isEqualToString:name]) [view setAccessibilityLabel:name];
}

void gpg_picker_update(void *ptr, const uint8_t *name, size_t len, NSRect bounds, NSRect visible,
                       size_t count, size_t selected, bool enabled) {
    GPGPickerGroup *group = (__bridge GPGPickerGroup *)ptr;
    NSView *host = group.superview;
    setLabel(group, name, len);
    group.selectionChanged = group.subviews.count && group.selected != selected;
    group.selected = selected;
    group.enabled = enabled;
    group.hidden = NSIsEmptyRect(visible) || !count;
    NSRect frame = NSIsEmptyRect(visible) ? NSZeroRect : visible;
    if (!host.isFlipped) frame.origin.y = NSHeight(host.bounds) - NSMaxY(visible);
    if (!NSEqualRects(group.frame,frame)) group.frame = frame;
    while (group.subviews.count > count) [group.subviews.lastObject removeFromSuperview];
    CGFloat width = count ? NSWidth(bounds) / count : 0;
    for (NSUInteger i = 0; i < count; i++) {
        GPGPickerChoice *choice;
        if (i == group.subviews.count) {
            choice = [[GPGPickerChoice alloc] initWithFrame:NSZeroRect];
            choice.index = i;
            [group addSubview:choice];
        } else choice = (GPGPickerChoice *)group.subviews[i];
        NSRect cell = NSMakeRect(NSMinX(bounds)+i*width, NSMinY(bounds), width, NSHeight(bounds));
        NSRect clipped = NSIntersectionRect(cell,visible);
        choice.hidden = NSIsEmptyRect(clipped);
        clipped.origin = NSMakePoint(NSMinX(clipped)-NSMinX(visible), 0);
        if (!NSEqualRects(choice.frame,clipped)) choice.frame = clipped;
    }
}
void gpg_picker_choice(void *ptr, size_t index, const uint8_t *name, size_t len, bool enabled) {
    GPGPickerGroup *group = (__bridge GPGPickerGroup *)ptr;
    GPGPickerChoice *choice = (GPGPickerChoice *)group.subviews[index];
    choice.enabled = enabled;
    setLabel(choice, name, len);
}
// Publish only after all of the choice labels are current.
void gpg_picker_commit(void *ptr, bool focused, size_t cursor) {
    GPGPickerGroup *group = (__bridge GPGPickerGroup *)ptr;
    NSView *target = cursor < group.subviews.count ? group.subviews[cursor] : nil;
    [group updateKeyboardFocus:group.enabled && focused target:target];
    if (!group.selectionChanged || group.hidden || group.selected >= group.subviews.count) return;
    NSAccessibilityPostNotification(group, NSAccessibilitySelectedChildrenChangedNotification);
    NSView *choice = group.subviews[group.selected];
    if (!choice.hidden) NSAccessibilityPostNotification(choice, NSAccessibilityValueChangedNotification);
}
void gpg_picker_drop(void *ptr) {
    GPGPickerGroup *group = (__bridge_transfer GPGPickerGroup *)ptr;
    group.action = NULL;
    [group removeFromSuperview];
}
