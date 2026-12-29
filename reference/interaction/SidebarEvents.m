// In the isolated recorder, log the notifications sent by the outline. Forward
// them unchanged to AppKit. This does not measure a screen reader's response.
#import <AppKit/AppKit.h>

static NSMutableArray *sidebarEvents;
static void recordSidebarEvent(id node, NSAccessibilityNotificationName name) {
    if ([name isEqual:NSAccessibilityRowExpandedNotification] ||
        [name isEqual:NSAccessibilityRowCollapsedNotification] ||
        [name isEqual:NSAccessibilityValueChangedNotification]) {
        if (!sidebarEvents) sidebarEvents = [NSMutableArray array];
        [sidebarEvents addObject:@[name, [node accessibilityLabel] ?: @""]];
    }
    NSAccessibilityPostNotification(node, name);
}

#define NSAccessibilityPostNotification recordSidebarEvent
