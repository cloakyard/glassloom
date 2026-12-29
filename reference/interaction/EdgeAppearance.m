// Linked only into the isolated desktop recorder. The application exits after
// a single study. No system appearance preferences are written.
#import <AppKit/AppKit.h>
void glassloom_edge_appearance(bool dark) {
    NSApp.appearance = [NSAppearance appearanceNamed:
        dark ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
}
