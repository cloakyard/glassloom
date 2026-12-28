#import <UIKit/UIKit.h>
@interface XCPointerEventPath : NSObject
- (instancetype)initForTouchAtPoint:(CGPoint)point offset:(double)offset NS_SWIFT_NAME(init(forTouchAt:offset:));
- (void)moveToPoint:(CGPoint)point atOffset:(double)offset NS_SWIFT_NAME(move(to:atOffset:));
- (void)liftUpAtOffset:(double)offset NS_SWIFT_NAME(liftUp(atOffset:));
@end
@interface XCSynthesizedEventRecord : NSObject
- (instancetype)initWithName:(NSString *)name interfaceOrientation:(NSInteger)orientation;
- (void)addPointerEventPath:(XCPointerEventPath *)path NS_SWIFT_NAME(add(_:));
@end
typedef void (^DragCompletion)(BOOL, NSError *);
@protocol DragSession <NSObject>
+ (id<DragSession>)sharedSession;
- (id)synthesizeEvent:(XCSynthesizedEventRecord *)record completion:(DragCompletion)completion;
@end
static inline id sendSearchDrag(XCSynthesizedEventRecord *record, DragCompletion completion) {
    Class<DragSession> session = NSClassFromString(@"XCTRunnerDaemonSession");
    if (![session respondsToSelector:@selector(sharedSession)]) return nil;
    id<DragSession> runner = [session sharedSession];
    if (![runner respondsToSelector:@selector(synthesizeEvent:completion:)]) return nil;
    return [runner synthesizeEvent:record completion:completion];
}
