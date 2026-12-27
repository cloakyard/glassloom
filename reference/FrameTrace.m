// Probe-only. Read the actual Metal drawable, including skips and repeated submissions.
#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>

static NSMutableArray *frames;
static NSMutableArray *buffers;
static NSMutableArray *wheels;
static CFTimeInterval epoch;

// Only the single-window layer experiment registers this hook. Count
// actual CV link lifetimes, independently of a request being accepted.
typedef struct {
    uint32_t created, dropped, callbacks, requests;
} LinkCounts;
static LinkCounts links, atFirstWheel;

void probe_frame_link(uint8_t event) {
    switch (event) {
        case 0: ++links.created; break;
        case 1: ++links.dropped; break;
        case 2: ++links.callbacks; break;
        case 3: ++links.requests; break;
    }
}

// The measurement hooks run synchronously on the encoding thread for the same drawable.
static _Thread_local uint32_t lensCount, copyCount;
static _Thread_local uint64_t copyPixels;
static _Thread_local double drawableWait;
static _Thread_local bool confirmedRedraws;

void probe_frame_wait(double milliseconds, bool confirmed) {
    drawableWait = milliseconds;
    confirmedRedraws = confirmed;
}

void probe_frame_backdrops(uint32_t lenses, uint32_t copies, uint64_t pixels) {
    lensCount = lenses;
    copyCount = copies;
    copyPixels = pixels;
}

static double now_ms(void) {
    return (CACurrentMediaTime() - epoch) * 1000;
}

void probe_frame_wheel_queued(uint32_t frame) {
    if (!wheels) {
        atFirstWheel = links;
        epoch = CACurrentMediaTime();
        wheels = [NSMutableArray array];
    }
    [wheels addObject:@[@(frame), @(now_ms())]];
}

void probe_frame_start(uint32_t frame, bool active) {
    if (!frames) {
        if (!wheels) epoch = CACurrentMediaTime();
        frames = [NSMutableArray array];
        buffers = [NSMutableArray array];
    }
    [frames addObject:@[@(frame), @(now_ms()), @(active)]];
}

void probe_frame_drawable(void *raw, void *commands, bool transaction, float imageX) {
    if (!frames) return;
    id<CAMetalDrawable> drawable = (__bridge id<CAMetalDrawable>)raw;
    id<MTLCommandBuffer> buffer = (__bridge id<MTLCommandBuffer>)commands;
    // Image X is the identity of the encoded scene, even if a newer frame has begun.
    NSMutableDictionary *row = [@{@"x": @(imageX), @"encoded": @(now_ms()),
        @"drawable_wait_ms": @(drawableWait), @"confirmed_redraws": @(confirmedRedraws),
        @"lenses": @(lensCount), @"copies": @(copyCount), @"copied_pixels": @(copyPixels),
        @"width": @(drawable.texture.width), @"height": @(drawable.texture.height),
        @"transaction": @(transaction), @"limit": @(drawable.layer.maximumDrawableCount),
        @"synchronized": @(drawable.layer.displaySyncEnabled)} mutableCopy];
    [buffers addObject:row];
    [buffer addCompletedHandler:^(id<MTLCommandBuffer> result) {
        @synchronized (buffers) {
            row[@"completed"] = @(result.status == MTLCommandBufferStatusCompleted);
            row[@"gpu_start"] = @((result.GPUStartTime - epoch) * 1000);
            row[@"gpu_end"] = @((result.GPUEndTime - epoch) * 1000);
            row[@"gpu_ms"] = @((result.GPUEndTime - result.GPUStartTime) * 1000);
        }
    }];
    [drawable addPresentedHandler:^(id<MTLDrawable> result) {
        @synchronized (buffers) {
            row[@"presented"] = @(result.presentedTime ? (result.presentedTime - epoch) * 1000 : 0);
        }
    }];
}

bool probe_frame_finish(void *host, const char *path) {
    NSView *view = (__bridge NSView *)host;
    NSWindow *window = view.window;
    NSScreen *screen = window.screen;
    id<MTLDevice> device = ((CAMetalLayer *)view.layer).device;
    NSRect screenBounds = [screen convertRectToBacking:screen.frame];
    @synchronized (buffers) {
        NSDictionary *trace = @{@"updates": frames, @"drawables": buffers, @"end": @(now_ms()),
            @"scale": @(window.backingScaleFactor), @"screen_width": @(screenBounds.size.width),
            @"screen_height": @(screenBounds.size.height), @"max_hz": @(screen.maximumFramesPerSecond),
            @"driver": [NSBundle bundleForClass:[device class]].bundleIdentifier ?: @"system Metal",
            @"driver_build": [[NSBundle bundleForClass:[device class]] objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"system",
            @"gpu": device.name ?: @"unknown", @"os": NSProcessInfo.processInfo.operatingSystemVersionString,
            @"appearance": view.effectiveAppearance.name, @"key": @(window.isKeyWindow),
            @"reduce_transparency": @(NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceTransparency),
            @"increase_contrast": @(NSWorkspace.sharedWorkspace.accessibilityDisplayShouldIncreaseContrast)};
        if (wheels) {
            NSMutableDictionary *input = [trace mutableCopy];
            input[@"wheel_queued"] = wheels;
            if (links.created || links.requests) {
                input[@"layer"] = @{
                    @"requests": @(links.requests - atFirstWheel.requests),
                    @"callbacks": @(links.callbacks - atFirstWheel.callbacks),
                    @"created": @(links.created - atFirstWheel.created),
                    @"dropped": @(links.dropped - atFirstWheel.dropped),
                    @"live_start": @(atFirstWheel.created - atFirstWheel.dropped),
                    @"live_end": @(links.created - links.dropped)
                };
            }
            trace = input;
        }
        NSData *data = [NSJSONSerialization dataWithJSONObject:trace options:NSJSONWritingSortedKeys error:nil];
        return [data writeToFile:[NSString stringWithUTF8String:path] atomically:YES];
    }
}
