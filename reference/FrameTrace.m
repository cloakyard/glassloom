// Probe-only. Read the actual Metal drawable, including skips and repeated submissions.
#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include "WindowStream.inc"

static NSMutableArray *frames;
static NSMutableArray *buffers;
static NSMutableArray *wheels;
static CFTimeInterval epoch;

// Single-window experiment only. Core Animation owns the drawable until
// the delegate returns. Only one submission may consume it per tick.
typedef void (*FrameStep)(void *);
static int requestedLatency;
static float actualLatency;
static NSUInteger starts, ticks;
static __unsafe_unretained id<CAMetalDrawable> offered;
static BOOL consumed;
static double deadline, targetPresentation;

API_AVAILABLE(macos(14.0))
@interface ProbeFrameDriver : NSObject <CAMetalDisplayLinkDelegate>
@property(nonatomic, weak) NSView *view;
@property(nonatomic, strong) CAMetalDisplayLink *link;
@property(nonatomic, assign) FrameStep step;
@end

@implementation ProbeFrameDriver
- (void)metalDisplayLink:(CAMetalDisplayLink *)link needsUpdate:(CAMetalDisplayLinkUpdate *)update {
    NSView *view = self.view;
    if (!view || self.link != link || !self.step || offered) return;
    @autoreleasepool {
        ++ticks;
        consumed = NO;
        offered = update.drawable;
        deadline = update.targetTimestamp;
        targetPresentation = update.targetPresentationTimestamp;
        self.step((__bridge void *)view);
        offered = nil;
    }
}
@end

bool probe_frame_latency(int latency) {
    if (@available(macOS 14.0, *)) {
        requestedLatency = latency;
        return true;
    }
    return false;
}

void probe_frame_driver(void *host, void *layer, FrameStep step) {
    if (@available(macOS 14.0, *)) {
        static ProbeFrameDriver *driver;
        NSView *view = (__bridge NSView *)host;
        if (driver && driver.view && driver.view != view) abort();
        driver.step = NULL;
        driver.link.delegate = nil;
        [driver.link invalidate];
        driver = nil;
        if (!step) return;
        CAMetalDisplayLink *link = [[CAMetalDisplayLink alloc]
            initWithMetalLayer:(__bridge CAMetalLayer *)layer];
        driver = [ProbeFrameDriver new];
        driver.view = view;
        driver.link = link;
        driver.step = step;
        link.delegate = driver;
        link.preferredFrameLatency = requestedLatency;
        actualLatency = link.preferredFrameLatency;
        int rate = MAX(1, view.window.screen.maximumFramesPerSecond);
        link.preferredFrameRateRange = CAFrameRateRangeMake(MIN(60, rate), rate, rate);
        [link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
        ++starts;
    }
}

void *probe_frame_acquire(void *layer) {
    if (!offered || consumed || (__bridge void *)offered.layer != layer) return NULL;
    consumed = YES;
    return (__bridge void *)offered;
}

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
static _Thread_local bool confirmedRedraws, schedulerReceipt;
static _Thread_local CFTimeInterval acquired;
static uint32_t restartMs;

// Optional. GPUI supplies static C strings and the exact elapsed duration
// used at the scheduling branch, before drawable acquisition and encoding.
static CFTimeInterval windowOpened;
static bool displayStart;
void probe_frame_display_start(void) {
    displayStart = true;
}
static _Thread_local const char *scheduleBranch;
static _Thread_local uint64_t scheduleElapsed;
static _Thread_local bool scheduleInput;

void probe_frame_schedule(const char *branch, uint64_t elapsedNs, bool hasInput) {
    if (!branch) windowOpened = CACurrentMediaTime();
    scheduleBranch = branch && branch[0] ? branch : NULL;
    scheduleElapsed = elapsedNs;
    scheduleInput = hasInput;
}

// Enable the additional callback clocks only for the restart study.
// No probe callback retains a drawable or a command buffer after return.
void probe_frame_restart(uint32_t milliseconds) {
    restartMs = milliseconds;
}

void probe_frame_receipt(bool requested) {
    schedulerReceipt = requested;
}

void probe_frame_wait(double milliseconds, bool confirmed) {
    if (restartMs) acquired = CACurrentMediaTime();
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

// Probe-only, read and written on the main thread. Record the first eligible
// callback even if the producer moves the update to the next refresh.
static BOOL observePressure, relievePressure;
static unsigned slowDraws, lastYield, pressureCount;
static double previousEncode;
static struct { unsigned step; double stamp; BOOL yield; } opportunities[288];

void probe_pressure_enable(bool relieve) {
    observePressure = YES;
    relievePressure = relieve;
}

bool probe_pressure_tick(uint32_t step) {
    if (!observePressure || pressureCount >= 288) abort();
    double stamp = now_ms();
    // Only after GPUI's startup boost, following two consecutive drawable
    // waits of at least 6 ms and a callback within 1 ms of encoding.
    BOOL defer = relievePressure && stamp >= (windowOpened - epoch) * 1000 + 1000
        && slowDraws >= 2 && stamp - previousEncode < 1 && step >= lastYield + 12;
    opportunities[pressureCount++] = (typeof(opportunities[0])){step, stamp, defer};
    if (defer) lastYield = step;
    return defer;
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
        @"scheduler_receipt": @(schedulerReceipt),
        @"drawable_wait_ms": @(drawableWait), @"confirmed_redraws": @(confirmedRedraws),
        @"lenses": @(lensCount), @"copies": @(copyCount), @"copied_pixels": @(copyPixels),
        @"width": @(drawable.texture.width), @"height": @(drawable.texture.height),
        @"transaction": @(transaction), @"limit": @(drawable.layer.maximumDrawableCount),
        @"synchronized": @(drawable.layer.displaySyncEnabled)} mutableCopy];
    if (observePressure) {
        previousEncode = [row[@"encoded"] doubleValue];
        slowDraws = drawableWait >= 6 ? slowDraws + 1 : 0;
    }
    if (scheduleBranch) {
        row[@"schedule"] = [NSString stringWithUTF8String:scheduleBranch];
        row[@"schedule_elapsed_ns"] = @(scheduleElapsed);
        row[@"schedule_has_input"] = @(scheduleInput);
    }
    if (consumed && offered == drawable) {
        row[@"link_tick"] = @(ticks);
        row[@"link_deadline"] = @((deadline - epoch) * 1000);
        row[@"link_target"] = @((targetPresentation - epoch) * 1000);
    }
    [buffers addObject:row];
    if (restartMs) {
        row[@"acquired"] = @((acquired - epoch) * 1000);
        [buffer addScheduledHandler:^(id<MTLCommandBuffer> __unused result) {
            double stamp = now_ms();
            @synchronized (buffers) {
                row[@"scheduled_callback"] = @(stamp);
            }
        }];
    }
    [buffer addCompletedHandler:^(id<MTLCommandBuffer> result) {
        double stamp = restartMs ? now_ms() : 0;
        @synchronized (buffers) {
            if (restartMs) row[@"completed_callback"] = @(stamp);
            row[@"completed"] = @(result.status == MTLCommandBufferStatusCompleted);
            row[@"gpu_start"] = @((result.GPUStartTime - epoch) * 1000);
            row[@"gpu_end"] = @((result.GPUEndTime - epoch) * 1000);
            row[@"gpu_ms"] = @((result.GPUEndTime - result.GPUStartTime) * 1000);
        }
    }];
    [drawable addPresentedHandler:^(id<MTLDrawable> result) {
        double stamp = restartMs ? now_ms() : 0;
        @synchronized (buffers) {
            if (restartMs) row[@"presented_callback"] = @(stamp);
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
        if (windowOpened) {
            NSMutableDictionary *info = [trace mutableCopy];
            info[@"window_open_ms"] = @((windowOpened - epoch) * 1000);
            if (displayStart) info[@"display_start"] = @YES;
            if (observePressure) {
                NSMutableArray *calls = [NSMutableArray arrayWithCapacity:pressureCount];
                for (unsigned i = 0; i < pressureCount; i++) {
                    [calls addObject:@[@(opportunities[i].step), @(opportunities[i].stamp),
                                       @(opportunities[i].yield)]];
                }
                info[@"pressure"] = @{@"relieve": @(relievePressure), @"calls": calls};
            }
            trace = info;
        }
        if (requestedLatency) {
            NSMutableDictionary *info = [trace mutableCopy];
            info[@"metal_link"] = @{@"latency": @(actualLatency), @"starts": @(starts),
                                    @"ticks": @(ticks)};
            trace = info;
        }
        if (wheels) {
            NSMutableDictionary *input = [trace mutableCopy];
            input[@"wheel_queued"] = wheels;
            if (samples && wheels.count > 72) {
                // Retain only the stable hold and the first few changes. The
                // capture covers this process's own photo test window alone.
                double restart = [wheels[72][1] doubleValue];
                input[@"window_samples"] = photo_samples(samples, probeStream, epoch, restart-225, restart+180);
                if (displaySamples) {
                    input[@"display_samples"] = photo_samples(displaySamples, displayStream, epoch, restart-225, restart+180);
                }
                input[@"photo"] = NSProcessInfo.processInfo.environment[@"GLASS_FRAME_PHOTO"] ?: @"coffee";
            }
            if (restartMs) input[@"restart_ms"] = @(restartMs);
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
