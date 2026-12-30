// Observe only the study's own window. The moving photograph is the step
// marker, so capturing requires no change to the render tree or GPU work.
#import <ScreenCaptureKit/ScreenCaptureKit.h>

static NSMutableArray *samples;
static SCStream *probeStream;
static size_t captureWidth;
enum { rowCount = 704 };

@interface WindowFrames : NSObject <SCStreamOutput>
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
        captureWidth < rowCount || CVPixelBufferGetWidth(image) != captureWidth || CVPixelBufferGetHeight(image) <= 160 ||
        CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly) != kCVReturnSuccess) return;
    uint8_t row[rowCount];
    const uint8_t *base = CVPixelBufferGetBaseAddress(image);
    const uint8_t *start = base + 160 * CVPixelBufferGetBytesPerRow(image) + 4 * (captureWidth / 2 - rowCount / 2);
    for (int i = 0; i < rowCount; ++i) row[i] = start[i * 4 + 1];
    CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
    double stamp = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(buffer));
    NSData *pixels = [NSData dataWithBytes:row length:sizeof(row)];
    @synchronized (samples) {
        [samples addObject:@[@(stamp), @(arrival), [pixels base64EncodedStringWithOptions:0]]];
    }
}
@end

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
            config.width = captureWidth = lround(source.frame.size.width * scale);
            config.height = lround(source.frame.size.height * scale);
            config.minimumFrameInterval = CMTimeMake(1, 120);
            config.pixelFormat = kCVPixelFormatType_32BGRA;
            config.queueDepth = 6;
            config.showsCursor = NO;
            config.ignoreShadowsSingleWindow = YES;
            probeStream = [[SCStream alloc] initWithFilter:filter configuration:config delegate:nil];
            static WindowFrames *output;
            output = [WindowFrames new];
            dispatch_queue_t queue = dispatch_queue_create("study.photo", DISPATCH_QUEUE_SERIAL);
            if (![probeStream addStreamOutput:output type:SCStreamOutputTypeScreen
                      sampleHandlerQueue:queue error:nil]) abort();
            [probeStream startCaptureWithCompletionHandler:^(NSError *failure) {
                if (failure) NSLog(@"Stream startup failed: %@", failure);
            }];
            break;
        }
    }];
}

static NSArray *window_samples(double origin) {
    NSMutableArray *result = [NSMutableArray array];
    @synchronized (samples) {
        for (NSArray *row in samples) {
            [result addObject:@[@(([row[0] doubleValue] - origin) * 1000),
                                @(([row[1] doubleValue] - origin) * 1000), row[2]]];
        }
    }
    [probeStream stopCaptureWithCompletionHandler:nil];
    return result;
}
