#import "focus_access.h"

#import <objc/runtime.h>

// AppKit enumerates direct subviews in insertion order. A conditional control
// mounts after its surviving siblings even when GPUI paints it before them.
// Only reconcile a mounting batch. Normal paints assign a sequence number
// without walking the view tree or changing any AppKit child.
static uint64_t paintSequence;
static char pendingOrderKey;

@implementation GPGFocusPeer {
    __weak NSView *_target;
    uint64_t _paintOrder;
}

- (void)scheduleSiblingOrder {
    NSView *parent = self.superview;
    if (!parent || objc_getAssociatedObject(parent, &pendingOrderKey)) return;
    objc_setAssociatedObject(parent, &pendingOrderKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    uint64_t first = _paintOrder;
    __weak NSView *weakParent = parent;
    dispatch_async(dispatch_get_main_queue(), ^{
        NSView *host = weakParent;
        if (!host) return;
        objc_setAssociatedObject(host, &pendingOrderKey, nil, OBJC_ASSOCIATION_ASSIGN);
        NSArray *views = host.subviews;
        // Keep unrelated native views and cached peers in their own slots.
        NSMutableIndexSet *slots = [NSMutableIndexSet indexSet];
        uint64_t previous = 0;
        BOOL ordered = YES;
        for (NSUInteger index = 0; index < views.count; ++index) {
            GPGFocusPeer *peer = views[index];
            if (![peer isKindOfClass:GPGFocusPeer.class] || peer->_paintOrder < first) continue;
            if (peer->_paintOrder < previous) ordered = NO;
            previous = peer->_paintOrder;
            [slots addIndex:index];
        }
        if (ordered) return;
        NSArray *sorted = [[views objectsAtIndexes:slots] sortedArrayUsingComparator:
            ^NSComparisonResult(GPGFocusPeer *a, GPGFocusPeer *b) {
                if (a->_paintOrder == b->_paintOrder) return NSOrderedSame;
                return a->_paintOrder < b->_paintOrder ? NSOrderedAscending : NSOrderedDescending;
            }];
        NSMutableArray *siblings = [views mutableCopy];
        [siblings replaceObjectsAtIndexes:slots withObjects:sorted];
        host.subviews = siblings;
        NSAccessibilityPostNotification(host, NSAccessibilityLayoutChangedNotification);
    });
}
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityFocused { return self.glassloomFocusedElement == self; }
- (NSView *)glassloomFocusedElement {
    NSView *target = _target;
    return self.hidden || target.hidden ? nil : target;
}
- (void)updateKeyboardFocus:(BOOL)focused {
    [self updateKeyboardFocus:focused target:self];
}
- (void)updateKeyboardFocus:(BOOL)focused target:(NSView *)target {
    BOOL mounting = _paintOrder == 0;
    _paintOrder = ++paintSequence;
    if (mounting) [self scheduleSiblingOrder];
    if (!focused) {
        _target = nil;
        return;
    }
    // A reveal can require a second paint. Keep the last announcement
    // through transient clipping, but never report a hidden peer to AppKit.
    if (self.hidden || !target || target.hidden || _target == target) return;
    _target = target;
    NSAccessibilityPostNotification(target, NSAccessibilityFocusedUIElementChangedNotification);
}
@end

// GPUI maps both finger movement and the inertial tail to Moved.
bool gpg_scroll_momentum(void) {
    NSEvent *event = NSApp.currentEvent;
    return event.type == NSEventTypeScrollWheel && event.hasPreciseScrollingDeltas &&
        event.momentumPhase != NSEventPhaseNone;
}

bool gpg_reduce_motion(void) {
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
}

void gpg_macos_control_version(uint32_t *major, uint32_t *minor) {
    NSOperatingSystemVersion version = NSProcessInfo.processInfo.operatingSystemVersion;
    *major = (uint32_t)version.majorVersion;
    *minor = (uint32_t)version.minorVersion;
}

bool gpg_button_app_active(void) {
    return NSApp.isActive;
}

// NSString copies the UTF-8 slices here, before the Rust borrow ends.
// A null book asks AppKit for the main bundle's Help Book.
void gpg_open_help_anchor(const uint8_t *anchor, size_t length,
                          const uint8_t *book, size_t bookLength) {
    if (!NSThread.isMainThread) return;
    NSString *topic = [[NSString alloc] initWithBytes:anchor length:length encoding:NSUTF8StringEncoding];
    NSString *name = book ? [[NSString alloc] initWithBytes:book length:bookLength encoding:NSUTF8StringEncoding] : nil;
    if (!topic.length || (book && !name.length)) return;
    [NSHelpManager.sharedHelpManager openHelpAnchor:topic inBook:name];
}

bool gpg_keyboard_navigation(void) {
    return NSApp.isFullKeyboardAccessEnabled;
}

typedef void (*GlassAXAction)(void *, bool);
typedef bool (*GlassAXHit)(void *, double, double);

// The menu owns focus while no command is highlighted. GPUI asks its direct
// subviews for the focused peer, so forward that query to the active row.
@interface GPGMenuPeer : GPGFocusPeer
@property(nonatomic) BOOL commandsVisible;
@property(nonatomic, copy) NSString *name;
@end

@implementation GPGMenuPeer
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilityMenuRole; }
// NSView defaults to disabled even when the menu can receive input.
// The individual command peers expose their own availability separately.
- (BOOL)isAccessibilityEnabled { return !self.hidden; }
- (NSString *)accessibilityLabel { return self.name; }
- (NSView *)glassloomFocusedElement {
    if (self.hidden) return nil;
    for (GPGFocusPeer *row in self.subviews) {
        NSView *target = row.glassloomFocusedElement;
        if (target) return target;
    }
    return [super glassloomFocusedElement];
}
@end

void *gpg_menu_peer_new(void *host) {
    GPGMenuPeer *peer = [[GPGMenuPeer alloc] initWithFrame:NSZeroRect];
    peer.hidden = YES;
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}
void gpg_menu_peer_update(void *ptr, const uint8_t *label, size_t length,
                          const double *rect, bool visible, bool focused) {
    GPGMenuPeer *peer = (__bridge GPGMenuPeer *)ptr;
    peer.name = [[NSString alloc] initWithBytes:label length:length encoding:NSUTF8StringEncoding];
    NSView *host = peer.superview;
    NSRect frame = NSMakeRect(rect[0], host.isFlipped ? rect[1] : NSHeight(host.bounds)-rect[1]-rect[3],
                              MAX(0, rect[2]), MAX(0, rect[3]));
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    peer.commandsVisible = visible;
    peer.hidden = (!visible && !focused) || NSIsEmptyRect(frame);
    [peer updateKeyboardFocus:focused && !peer.hidden];
}
void gpg_menu_peer_drop(void *ptr) {
    GPGMenuPeer *peer = (__bridge_transfer GPGMenuPeer *)ptr;
    [peer updateKeyboardFocus:NO];
    peer.hidden = YES;
    [peer removeFromSuperview];
}

// GPUI 0.2.2 paints the button and owns all mouse and keyboard input. This peer
// exposes its visible bounds and action through AppKit's accessibility tree.
@interface GPGGlassButtonPeer : GPGFocusPeer <NSAccessibilityButton>
@property(nonatomic) void *context;
@property(nonatomic) GlassAXAction bridge;
@property(nonatomic) GlassAXHit hit;
@property(nonatomic) BOOL available;
@property(nonatomic) BOOL toggle;
@property(nonatomic) BOOL menuButton;
@property(nonatomic) BOOL menuItem;
@property(nonatomic) BOOL expanded;
@property(nonatomic) BOOL checkbox;
@property(nonatomic) uint8_t checked;
@property(nonatomic, copy) NSString *name;
@property(nonatomic, copy) NSURL *destination;
@end

@implementation GPGGlassButtonPeer
// The native view ignores ordinary mouse hits so GPUI can track drags.
// For accessibility use the clipped frame, then the last rendered hitbox
// to reject covered buttons without dispatching input or changing focus.
- (id)glassloomAccessibilityHit:(NSPoint)screen {
    if (self.hiddenOrHasHiddenAncestor || !self.context || !self.hit ||
        !NSPointInRect(screen, self.accessibilityFrame)) return nil;
    NSView *host = self.superview;
    NSPoint point = [host convertPoint:[self.window convertPointFromScreen:screen] fromView:nil];
    CGFloat y = host.isFlipped ? point.y : NSHeight(host.bounds) - point.y;
    return self.hit(self.context, point.x, y) ? self : nil;
}
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole {
    if (self.destination) return NSAccessibilityLinkRole;
    if (self.menuButton) return NSAccessibilityMenuButtonRole;
    if (self.menuItem) return NSAccessibilityMenuItemRole;
    return self.toggle ? NSAccessibilityCheckBoxRole : NSAccessibilityButtonRole;
}
- (NSURL *)accessibilityURL { return self.destination; }
- (BOOL)isAccessibilityExpanded { return self.expanded; }
- (BOOL)isAccessibilitySelected { return self.menuItem && self.isAccessibilityFocused; }
- (NSString *)accessibilitySubrole { return self.toggle && !self.checkbox ? @"AXToggle" : nil; }
- (id)accessibilityValue { return self.toggle ? @(self.checked) : nil; }
- (NSString *)accessibilityLabel { return self.name; }
- (BOOL)isAccessibilityEnabled { return self.available; }
- (BOOL)sendFocusOnly:(BOOL)focusOnly {
    if (!self.available || self.hidden || !self.bridge) return NO;
    glass_request_accessibility_display(self.menuItem ? self.superview : self);
    self.bridge(self.context, focusOnly);
    return YES;
}
- (BOOL)accessibilityPerformPress { return [self sendFocusOnly:NO]; }
- (void)setAccessibilityFocused:(BOOL)focused {
    if (focused) [self sendFocusOnly:YES];
}
@end

void *gpg_button_peer_new(void *host, void *context, GlassAXAction action, GlassAXHit hit) {
    GPGGlassButtonPeer *peer = [[GPGGlassButtonPeer alloc] initWithFrame:NSZeroRect];
    peer.context = context;
    peer.bridge = action;
    peer.hit = hit;
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}

void gpg_button_peer_update(void *ptr, const uint8_t *label, size_t length,
                            double x, double y, double w, double h, bool enabled, bool focused, bool toggle, bool checkbox, uint8_t checked) {
    GPGGlassButtonPeer *peer = (__bridge GPGGlassButtonPeer *)ptr;
    NSString *name = [[NSString alloc] initWithBytes:label length:length encoding:NSUTF8StringEncoding];
    BOOL changed = peer.name && peer.checked != checked;
    peer.name = name;
    peer.toggle = toggle;
    peer.checkbox = checkbox;
    peer.checked = checked;
    peer.available = enabled;
    NSView *parent = peer.superview;
    NSView *host = peer.menuItem ? parent.superview : parent;
    peer.hidden = w <= 0 || h <= 0 || (peer.menuItem && !((GPGMenuPeer *)parent).commandsVisible);
    NSRect frame = NSMakeRect(x, host.isFlipped ? y : NSHeight(host.bounds)-y-h, MAX(w,0), MAX(h,0));
    if (peer.menuItem) frame = [parent convertRect:frame fromView:host];
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    [peer updateKeyboardFocus:enabled && focused];
    if (toggle && changed && !peer.hidden) NSAccessibilityPostNotification(peer, NSAccessibilityValueChangedNotification);
}
void gpg_button_peer_link(void *ptr, const uint8_t *url, size_t length) {
    GPGGlassButtonPeer *peer = (__bridge GPGGlassButtonPeer *)ptr;
    NSString *value = length ? [[NSString alloc] initWithBytes:url length:length encoding:NSUTF8StringEncoding] : nil;
    if (value == nil && !peer.destination) return;
    if ([peer.destination.absoluteString isEqualToString:value]) return;
    peer.destination = value ? [NSURL URLWithString:value] : nil;
    NSAccessibilityPostNotification(peer, NSAccessibilityValueChangedNotification);
}
void gpg_button_peer_menu(void *ptr, void *owner, bool expanded) {
    GPGGlassButtonPeer *peer = (__bridge GPGGlassButtonPeer *)ptr;
    NSView *menu = (__bridge NSView *)owner;
    if (menu && peer.superview != menu) [menu addSubview:peer];
    peer.menuItem = menu != nil;
    peer.menuButton = menu == nil;
    peer.expanded = expanded;
}
void gpg_button_peer_drop(void *ptr) {
    GPGGlassButtonPeer *peer = (__bridge_transfer GPGGlassButtonPeer *)ptr;
    peer.bridge = NULL;
    peer.hit = NULL;
    peer.context = NULL;
    [peer removeFromSuperview];
}

// A standalone label has no actions and never takes pointer or keyboard focus.
@interface GlassLabelPeer : NSView
@property(nonatomic, copy) NSString *title;
@end

@implementation GlassLabelPeer
- (NSView *)hitTest:(NSPoint)point { return nil; }
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilityStaticTextRole; }
- (id)accessibilityValue { return self.title; }
@end

void *glass_label_new(void *host) {
    GlassLabelPeer *peer = [[GlassLabelPeer alloc] initWithFrame:NSZeroRect];
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}
void glass_label_update(void *ptr, const uint8_t *title, size_t length, const double *rect, bool announce) {
    GlassLabelPeer *peer = (__bridge GlassLabelPeer *)ptr;
    NSString *name = [[NSString alloc] initWithBytes:title length:length encoding:NSUTF8StringEncoding];
    BOOL changed = peer.title && ![peer.title isEqualToString:name];
    peer.title = name;
    peer.hidden = rect[2] <= 0 || rect[3] <= 0;
    NSView *host = peer.superview;
    NSRect frame = NSMakeRect(rect[0], host.isFlipped ? rect[1] : NSHeight(host.bounds)-rect[1]-rect[3],
                              MAX(0, rect[2]), MAX(0, rect[3]));
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    if (changed) NSAccessibilityPostNotification(peer, NSAccessibilityValueChangedNotification);
    if (changed && announce && !peer.hidden && name.length && peer.window.isKeyWindow) {
        NSAccessibilityPostNotificationWithUserInfo(peer.window, NSAccessibilityAnnouncementRequestedNotification,
            @{ NSAccessibilityAnnouncementKey: name, NSAccessibilityPriorityKey: @(NSAccessibilityPriorityMedium) });
    }
}
void glass_label_drop(void *ptr) {
    GlassLabelPeer *peer = (__bridge_transfer GlassLabelPeer *)ptr;
    [peer removeFromSuperview];
}

// AppKit queries the GPUI view's focused peer while a dialog owns the
// keyboard. Its actions remain separate button peers with their own focus.
@interface GPGSheetPeer : GPGFocusPeer
@property(nonatomic, copy) NSString *heading;
@property(nonatomic, copy) NSString *message;
@end

@implementation GPGSheetPeer
- (BOOL)isAccessibilityElement { return !self.hidden; }
- (NSString *)accessibilityRole { return NSAccessibilitySheetRole; }
- (BOOL)isAccessibilityModal { return YES; }
- (NSString *)accessibilityTitle { return self.heading; }
- (NSString *)accessibilityLabel { return self.message; }
@end

void *gpg_sheet_peer_new(void *host) {
    GPGSheetPeer *peer = [[GPGSheetPeer alloc] initWithFrame:NSZeroRect];
    peer.hidden = YES;
    [(__bridge NSView *)host addSubview:peer];
    return (__bridge_retained void *)peer;
}
void gpg_sheet_peer_update(void *ptr, const uint8_t *title, size_t titleLen,
                           const uint8_t *message, size_t messageLen,
                           const double *rect, bool focused) {
    GPGSheetPeer *peer = (__bridge GPGSheetPeer *)ptr;
    peer.heading = [[NSString alloc] initWithBytes:title length:titleLen encoding:NSUTF8StringEncoding];
    peer.message = [[NSString alloc] initWithBytes:message length:messageLen encoding:NSUTF8StringEncoding];
    NSView *host = peer.superview;
    NSRect frame = NSMakeRect(rect[0], host.isFlipped ? rect[1] : NSHeight(host.bounds)-rect[1]-rect[3],
                              MAX(0, rect[2]), MAX(0, rect[3]));
    if (!NSEqualRects(frame, peer.frame)) peer.frame = frame;
    peer.hidden = NSIsEmptyRect(frame);
    [peer updateKeyboardFocus:focused && !peer.hidden];
}
void gpg_sheet_peer_drop(void *ptr) {
    GPGSheetPeer *peer = (__bridge_transfer GPGSheetPeer *)ptr;
    [peer updateKeyboardFocus:NO];
    [peer removeFromSuperview];
}

// The GPUI host owns the menu bar, action tags, target and keyboard layout.
// Change only the caption. AppKit can add services at runtime, so verify
// the original name and selector before touching an installed item.
void glass_command_title(const uint8_t *menu, size_t menuLen, size_t index,
                         const uint8_t *original, size_t originalLen,
                         const uint8_t *title, size_t titleLen) {
    NSString *name = [[NSString alloc] initWithBytes:menu length:menuLen encoding:NSUTF8StringEncoding];
    NSMenu *group = [NSApp.mainMenu itemWithTitle:name].submenu;
    if (index >= (NSUInteger)group.numberOfItems) return;
    NSMenuItem *item = [group itemAtIndex:index];
    if (item.action != NSSelectorFromString(@"handleGPUIMenuItem:")) return;
    static char originalKey;
    NSString *installed = objc_getAssociatedObject(item, &originalKey) ?: item.title;
    NSString *expected = [[NSString alloc] initWithBytes:original length:originalLen encoding:NSUTF8StringEncoding];
    if (![installed isEqualToString:expected]) return;
    NSString *caption = [[NSString alloc] initWithBytes:title length:titleLen encoding:NSUTF8StringEncoding];
    if ([item.title isEqualToString:caption]) return;
    if (!objc_getAssociatedObject(item, &originalKey)) {
        objc_setAssociatedObject(item, &originalKey, installed, OBJC_ASSOCIATION_COPY_NONATOMIC);
    }
    item.title = caption;
}
