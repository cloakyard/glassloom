#import <AppKit/AppKit.h>

// Only this disposable measurement process changes its appearance.
void luminance_appearance(bool dark) {
    NSApp.appearance = [NSAppearance appearanceNamed:
        dark ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
}
