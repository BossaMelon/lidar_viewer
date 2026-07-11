#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

@interface HPPointCloudFrame : NSObject
@property(nonatomic, readonly) NSData *vertices;
@property(nonatomic, readonly) NSUInteger pointCount;
@property(nonatomic, readonly) uint64_t generation;
@end

@interface HPReceiverStatistics : NSObject
@property(nonatomic, readonly) uint64_t receivedPackets;
@property(nonatomic, readonly) uint64_t parsedPackets;
@property(nonatomic, readonly) uint64_t parseErrors;
@property(nonatomic, readonly) uint64_t completedFrames;
@property(nonatomic, readonly) uint64_t sequenceGaps;
@property(nonatomic, readonly) uint64_t droppedScans;
@property(nonatomic, readonly) uint64_t latestFrameBlocks;
@property(nonatomic, readonly) uint64_t currentFrameBlocks;
@property(nonatomic, readonly) uint64_t uiReplaced;
@property(nonatomic, readonly) NSInteger socketReceiveBufferBytes;
@end

@interface HPReceiver : NSObject {
@private
    void *_implementation;
}
- (instancetype)initWithPort:(uint16_t)port NS_DESIGNATED_INITIALIZER;
- (instancetype)init NS_UNAVAILABLE;
- (nullable NSString *)start;
- (void)stop;
- (nullable HPPointCloudFrame *)takeLatestFrame;
- (HPReceiverStatistics *)statistics;
@end

NS_ASSUME_NONNULL_END
