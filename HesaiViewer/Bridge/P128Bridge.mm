#import "P128Bridge.h"

#include "../Core/UdpReceiver.hpp"

#include <memory>
#include <stdexcept>

namespace {

struct ReceiverImplementation {
    explicit ReceiverImplementation(std::uint16_t port) : receiver(port) {}
    hesai::UdpReceiver receiver;
    std::uint64_t generation = 0;
};

ReceiverImplementation *implementation(void *pointer) {
    return static_cast<ReceiverImplementation *>(pointer);
}

}  // namespace

@interface HPPointCloudFrame ()
@property(nonatomic, readwrite) NSData *vertices;
@property(nonatomic, readwrite) NSUInteger pointCount;
@property(nonatomic, readwrite) uint64_t generation;
@end

@implementation HPPointCloudFrame
@end

@interface HPReceiverStatistics ()
@property(nonatomic, readwrite) uint64_t receivedPackets;
@property(nonatomic, readwrite) uint64_t parsedPackets;
@property(nonatomic, readwrite) uint64_t parseErrors;
@property(nonatomic, readwrite) uint64_t completedFrames;
@property(nonatomic, readwrite) uint64_t sequenceGaps;
@property(nonatomic, readwrite) uint64_t droppedScans;
@property(nonatomic, readwrite) uint64_t latestFrameBlocks;
@property(nonatomic, readwrite) uint64_t currentFrameBlocks;
@property(nonatomic, readwrite) uint64_t uiReplaced;
@property(nonatomic, readwrite) NSInteger socketReceiveBufferBytes;
@end

@implementation HPReceiverStatistics
@end

@implementation HPReceiver

- (instancetype)initWithPort:(uint16_t)port {
    self = [super init];
    if (self) {
        try {
            _implementation = new ReceiverImplementation(port);
        } catch (const std::exception &) {
            return nil;
        }
    }
    return self;
}

- (void)dealloc {
    if (_implementation != nullptr) {
        implementation(_implementation)->receiver.stop();
        delete implementation(_implementation);
        _implementation = nullptr;
    }
}

- (NSString *)start {
    try {
        implementation(_implementation)->receiver.start();
        return nil;
    } catch (const std::exception &exception) {
        return [NSString stringWithUTF8String:exception.what()];
    }
}

- (void)stop {
    implementation(_implementation)->receiver.stop();
}

- (HPPointCloudFrame *)takeLatestFrame {
    auto frame = implementation(_implementation)->receiver.takeLatestFrame();
    if (!frame) {
        return nil;
    }
    HPPointCloudFrame *result = [[HPPointCloudFrame alloc] init];
    result.pointCount = frame->points.size();
    result.vertices = [NSData dataWithBytes:frame->points.data()
                                    length:frame->points.size() * sizeof(hesai::PointXYZI)];
    result.generation = ++implementation(_implementation)->generation;
    return result;
}

- (HPReceiverStatistics *)statistics {
    const hesai::ReceiverStatistics source = implementation(_implementation)->receiver.statistics();
    HPReceiverStatistics *result = [[HPReceiverStatistics alloc] init];
    result.receivedPackets = source.receivedPackets;
    result.parsedPackets = source.parsedPackets;
    result.parseErrors = source.parseErrors;
    result.completedFrames = source.completedFrames;
    result.sequenceGaps = source.sequenceGaps;
    result.droppedScans = source.droppedScans;
    result.latestFrameBlocks = source.latestFrameBlocks;
    result.currentFrameBlocks = source.currentFrameBlocks;
    result.uiReplaced = source.uiReplaced;
    result.socketReceiveBufferBytes = source.socketReceiveBufferBytes;
    return result;
}

@end
