// Sample only the probe's own window. The same strip of the moving photo
// identifies an input independently of the drawable's presentation receipt.
#import <ScreenCaptureKit/ScreenCaptureKit.h>

enum { rowCount = 704, displayRows = 16 };
static NSMutableArray *samples, *displaySamples;
static SCStream *probeStream, *displayStream;

@interface WindowFrames : NSObject <SCStreamOutput>
@property(nonatomic, strong) NSMutableArray *rows;
@property(nonatomic) size_t width, y;
@end

@implementation WindowFrames
- (void)stream:(SCStream *)stream didOutputSampleBuffer:(CMSampleBufferRef)buffer
        ofType:(SCStreamOutputType)type {
    double arrival = CACurrentMediaTime();
    if (type != SCStreamOutputTypeScreen) return;
    CVPixelBufferRef image = CMSampleBufferGetImageBuffer(buffer);
    NSArray *metadata = (__bridge NSArray *)CMSampleBufferGetSampleAttachmentsArray(buffer, false);
    NSNumber *status = metadata.firstObject[SCStreamFrameInfoStatus];
    if (!image || !status || status.intValue != SCFrameStatusComplete ||
        CVPixelBufferGetPixelFormatType(image) != kCVPixelFormatType_32BGRA ||
        _width < rowCount || CVPixelBufferGetWidth(image) != _width || CVPixelBufferGetHeight(image) <= _y ||
        CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly) != kCVReturnSuccess) return;
    uint8_t row[rowCount];
    const uint8_t *base = CVPixelBufferGetBaseAddress(image);
    const uint8_t *start = base + _y * CVPixelBufferGetBytesPerRow(image) + 4 * (_width / 2 - rowCount / 2);
    for (int i = 0; i < rowCount; ++i) row[i] = start[i * 4 + 1];
    CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
    double stamp = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(buffer));
    NSData *pixels = [NSData dataWithBytes:row length:sizeof(row)];
    @synchronized (_rows) {
        [_rows addObject:@[@(stamp), @(arrival), pixels]];
    }
}
@end

static SCStream *observe_photo(SCContentFilter *filter, SCStreamConfiguration *config,
                              WindowFrames *output, NSMutableArray *rows, size_t y) {
    config.minimumFrameInterval = CMTimeMake(1, 120);
    config.pixelFormat = kCVPixelFormatType_32BGRA;
    config.queueDepth = 6;
    config.showsCursor = NO;
    output.rows = rows;
    output.y = y;
    output.width = config.width;
    SCStream *stream = [[SCStream alloc] initWithFilter:filter configuration:config delegate:nil];
    dispatch_queue_t queue = dispatch_queue_create("study.photo", DISPATCH_QUEUE_SERIAL);
    if (![stream addStreamOutput:output type:SCStreamOutputTypeScreen
              sampleHandlerQueue:queue error:nil]) return nil;
    [stream startCaptureWithCompletionHandler:^(NSError *failure) {
        if (failure) NSLog(@"Stream startup failed: %@", failure);
    }];
    return stream;
}

void start_window_stream(void *host) {
    NSView *view = (__bridge NSView *)host;
    CGWindowID target = (CGWindowID)view.window.windowNumber;
    CGFloat scale = view.window.backingScaleFactor;
    samples = [NSMutableArray array];
    [SCShareableContent getCurrentProcessShareableContentWithCompletionHandler:^(SCShareableContent *list, NSError *error) {
        if (error) {
            NSLog(@"Window list unavailable: %@", error);
            return;
        }
        for (SCWindow *source in list.windows) {
            if (source.windowID != target) continue;
            SCContentFilter *filter = [[SCContentFilter alloc] initWithDesktopIndependentWindow:source];
            SCStreamConfiguration *config = [SCStreamConfiguration new];
            config.width = lround(source.frame.size.width * scale);
            config.height = lround(source.frame.size.height * scale);
            config.ignoreShadowsSingleWindow = YES;
            static WindowFrames *output;
            output = [WindowFrames new];
            probeStream = observe_photo(filter, config, output, samples, 160);
            break;
        }
    }];
}

// Never request new recording privileges or fall back to an unfiltered screen.
// A second stream is opt-in and samples a 704 by 16 px strip at the same row.
bool start_display_strip(void *host) {
    if (!CGPreflightScreenCaptureAccess()) return false;
    NSView *view = (__bridge NSView *)host;
    CGWindowID target = (CGWindowID)view.window.windowNumber;
    if (view.window.backingScaleFactor != 2) return false;
    displaySamples = [NSMutableArray array];
    [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
        completionHandler:^(SCShareableContent *list, NSError *error) {
        if (error) {
            NSLog(@"Display list unavailable: %@", error);
            return;
        }
        for (SCWindow *source in list.windows) {
            if (source.windowID != target) continue;
            for (SCDisplay *display in list.displays) {
                if (!CGRectContainsRect(display.frame, source.frame)) continue;
                SCContentFilter *filter = [[SCContentFilter alloc] initWithDisplay:display includingWindows:@[source]];
                filter.includeMenuBar = NO;
                SCStreamConfiguration *config = [SCStreamConfiguration new];
                config.sourceRect = CGRectMake(CGRectGetMidX(source.frame) - CGRectGetMinX(display.frame) - rowCount/4,
                    CGRectGetMinY(source.frame) - CGRectGetMinY(display.frame) + 80 - displayRows/4,
                    rowCount/2, displayRows/2);
                config.width = rowCount;
                config.height = displayRows;
                static WindowFrames *output;
                output = [WindowFrames new];
                displayStream = observe_photo(filter, config, output, displaySamples, displayRows/2);
                return;
            }
        }
    }];
    return true;
}

static NSArray *photo_samples(NSMutableArray *rows, SCStream *stream, double origin,
                              double from, double until) {
    NSMutableArray *result = [NSMutableArray array];
    @synchronized (rows) {
        for (NSArray *row in rows) {
            double time = ([row[0] doubleValue] - origin) * 1000;
            if (time < from || time > until) continue;
            [result addObject:@[@(time), @(([row[1] doubleValue] - origin) * 1000),
                                [row[2] base64EncodedStringWithOptions:0]]];
        }
    }
    [stream stopCaptureWithCompletionHandler:nil];
    return result;
}
