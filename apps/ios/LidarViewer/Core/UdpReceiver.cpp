#include "UdpReceiver.hpp"

#include <arpa/inet.h>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <stdexcept>
#include <sys/socket.h>
#include <unistd.h>
#include <utility>
#include <vector>

namespace hesai {

UdpReceiver::UdpReceiver(std::uint16_t port) : port_(port) {
    if (port_ == 0) {
        throw std::invalid_argument("UDP port must not be zero");
    }
}

UdpReceiver::~UdpReceiver() {
    stop();
}

void UdpReceiver::start() {
    if (running_) {
        return;
    }
    resetSession();

    socketFile_ = socket(AF_INET, SOCK_DGRAM, 0);
    if (socketFile_ < 0) {
        throw std::runtime_error("failed to create UDP socket");
    }
    const int reuse = 1;
    (void)setsockopt(socketFile_, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
    const int requestedBuffer = 4 * 1024 * 1024;
    (void)setsockopt(socketFile_, SOL_SOCKET, SO_RCVBUF, &requestedBuffer, sizeof(requestedBuffer));
    const timeval timeout{0, 200000};
    (void)setsockopt(socketFile_, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));

    int actualBuffer = 0;
    socklen_t actualBufferSize = sizeof(actualBuffer);
    (void)getsockopt(socketFile_, SOL_SOCKET, SO_RCVBUF, &actualBuffer, &actualBufferSize);

    sockaddr_in address{};
    address.sin_family = AF_INET;
    address.sin_port = htons(port_);
    address.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(socketFile_, reinterpret_cast<sockaddr*>(&address), sizeof(address)) != 0) {
        close(socketFile_);
        socketFile_ = -1;
        throw std::runtime_error("failed to bind UDP socket on port " + std::to_string(port_));
    }
    {
        std::lock_guard<std::mutex> lock(stateMutex_);
        statistics_.socketReceiveBufferBytes = actualBuffer;
    }
    running_ = true;
    receiveThread_ = std::thread(&UdpReceiver::receiveLoop, this);
}

void UdpReceiver::stop() {
    if (!running_.exchange(false)) {
        return;
    }
    if (socketFile_ >= 0) {
        shutdown(socketFile_, SHUT_RDWR);
        close(socketFile_);
        socketFile_ = -1;
    }
    if (receiveThread_.joinable()) {
        receiveThread_.join();
    }
}

std::shared_ptr<const CompletedFrame> UdpReceiver::takeLatestFrame() {
    std::lock_guard<std::mutex> lock(stateMutex_);
    return std::exchange(latestFrame_, nullptr);
}

ReceiverStatistics UdpReceiver::statistics() const {
    std::lock_guard<std::mutex> lock(stateMutex_);
    ReceiverStatistics result = statistics_;
    const FrameStatistics frame = assembler_.statistics();
    result.completedFrames = frame.completedFrames;
    result.sequenceGaps = frame.sequenceGaps;
    result.droppedScans = frame.droppedScans;
    result.latestFrameBlocks = frame.latestFrameBlocks;
    result.currentFrameBlocks = frame.currentFrameBlocks;
    return result;
}

void UdpReceiver::resetSession() {
    std::lock_guard<std::mutex> lock(stateMutex_);
    assembler_.reset();
    latestFrame_.reset();
    statistics_ = {};
}

void UdpReceiver::receiveLoop() {
    const int socketFile = socketFile_;
    const auto sessionStart = std::chrono::steady_clock::now();
    std::vector<std::uint8_t> buffer(65536);
    while (running_) {
        const ssize_t received = recvfrom(socketFile, buffer.data(), buffer.size(), 0, nullptr, nullptr);
        if (received < 0) {
            if (!running_) {
                break;
            }
            if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) {
                continue;
            }
            continue;
        }

        {
            std::lock_guard<std::mutex> lock(stateMutex_);
            ++statistics_.receivedPackets;
        }
        try {
            const float timestamp = std::chrono::duration<float>(
                std::chrono::steady_clock::now() - sessionStart
            ).count();
            ParsedPacket packet = parser_.parse(
                buffer.data(),
                static_cast<std::size_t>(received),
                timestamp
            );
            std::lock_guard<std::mutex> lock(stateMutex_);
            ++statistics_.parsedPackets;
            auto completed = assembler_.add(std::move(packet));
            if (completed) {
                if (latestFrame_) {
                    ++statistics_.uiReplaced;
                }
                latestFrame_ = std::make_shared<const CompletedFrame>(std::move(*completed));
            }
        } catch (const ParseError&) {
            std::lock_guard<std::mutex> lock(stateMutex_);
            ++statistics_.parseErrors;
        }
    }
}

}  // namespace hesai
