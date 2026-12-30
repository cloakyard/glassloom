// Test-only process. Only the two preference getters in this disposable
// executable change. Post to the workspace's process-local center and let
// the production GPUI observer update the hidden window.
#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#import <stdatomic.h>

static atomic_bool contrast, reduced;
static atomic_uint reads;

static BOOL testContrast(id self, SEL cmd) {
    atomic_fetch_add(&reads, 1);
    return contrast;
}

static BOOL testReduced(id self, SEL cmd) {
    return reduced;
}

void install_test_preferences(void) {
    NSWorkspace *ws = NSWorkspace.sharedWorkspace;
    Class cls = object_getClass(ws);
    SEL high = @selector(accessibilityDisplayShouldIncreaseContrast);
    SEL solid = @selector(accessibilityDisplayShouldReduceTransparency);
    class_replaceMethod(cls, high, (IMP)testContrast, method_getTypeEncoding(class_getInstanceMethod(cls, high)));
    class_replaceMethod(cls, solid, (IMP)testReduced, method_getTypeEncoding(class_getInstanceMethod(cls, solid)));
}

void set_test_preferences(bool high, bool solid) {
    contrast = high;
    reduced = solid;
    [NSWorkspace.sharedWorkspace.notificationCenter
        postNotificationName:NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification
        object:NSWorkspace.sharedWorkspace];
}

unsigned int take_contrast_reads(void) {
    return atomic_exchange(&reads, 0);
}
