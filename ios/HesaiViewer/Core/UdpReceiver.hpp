#pragma once

#include "FrameAssembler.hpp"
#include "P128Parser.hpp"

#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <thread>

namespace hesai {

struct ReceiverStatistics {
    std::uint64_t receivedPackets = 0;
    std::uint64_t parsedPackets = 0;
    std::uint64_t parseErrors = 0;
    std::uint64_t completedFrames = 0;
    std::uint64_t sequenceGaps = 0;
    std::uint64_t droppedScans = 0;
    std::uint64_t latestFrameBlocks = 0;
    std::uint64_t currentFrameBlocks = 0;
    std::uint64_t uiReplaced = 0;
    int socketReceiveBufferBytes = 0;
};

class UdpReceiver {
public:
    explicit UdpReceiver(std::uint16_t port);
    ~UdpReceiver();

    UdpReceiver(const UdpReceiver&) = delete;
    UdpReceiver& operator=(const UdpReceiver&) = delete;

    void start();
    void stop();
    std::shared_ptr<const CompletedFrame> takeLatestFrame();
    ReceiverStatistics statistics() const;

private:
    void receiveLoop();
    void resetSession();

    std::uint16_t port_;
    int socketFile_ = -1;
    std::atomic<bool> running_ = false;
    std::thread receiveThread_;
    P128Parser parser_;
    FrameAssembler assembler_;

    mutable std::mutex stateMutex_;
    std::shared_ptr<const CompletedFrame> latestFrame_;
    ReceiverStatistics statistics_;
};

}  // namespace hesai

