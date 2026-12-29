// Linked only to the replay executable. Supply one local destination through
// AppKit's picker delegate. The real picker owns selection and cancellation.
#import <AppKit/AppKit.h>
@interface GlassShareDelegate : NSObject <NSSharingServicePickerDelegate>
@end

@implementation GlassShareDelegate (LocalDestination)
- (NSArray<NSSharingService *> *)sharingServicePicker:(NSSharingServicePicker *)picker
                             sharingServicesForItems:(NSArray *)items
                             proposedSharingServices:(NSArray<NSSharingService *> *)services {
    NSCAssert(items.count == 1, @"Unexpected payload");
    id item = items.firstObject;
    BOOL url = [item isKindOfClass:NSURL.class];
    NSString *value = url ? [item absoluteString] : item;
    NSCAssert([value isKindOfClass:NSString.class], @"Unexpected item");

    NSSharingService *draft = [[NSSharingService alloc]
        initWithTitle:@"Glassloom Local Draft"
        image:[NSImage imageWithSystemSymbolName:@"doc.text" accessibilityDescription:nil]
        alternateImage:nil handler:^{
            NSString *folder = NSProcessInfo.processInfo.environment[@"GLASS_DRAFT_DIR"];
            NSWorkspaceOpenConfiguration *config = NSWorkspaceOpenConfiguration.configuration;
            config.createsNewApplicationInstance = YES;
            config.arguments = @[folder, url ? @"URL" : @"text", value];
            NSURL *app = [NSURL fileURLWithPath:[folder stringByAppendingPathComponent:@"Draft.app"]];
            [NSWorkspace.sharedWorkspace openApplicationAtURL:app configuration:config
                completionHandler:^(NSRunningApplication *receiver, NSError *error) {
                    if (error) NSLog(@"Draft failed: %@", error);
                }];
        }];
    return @[draft];
}
@end
