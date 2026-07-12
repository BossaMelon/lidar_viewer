#include "../LidarViewer/Core/UdpReceiver.hpp"
#include "P128PacketFixture.hpp"

#include <arpa/inet.h>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>

namespace {

std::uint16_t freePort() {
    const int socketFile = socket(AF_INET, SOCK_DGRAM, 0);
    assert(socketFile >= 0);
    sockaddr_in address{};
    address.sin_family = AF_INET;
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    address.sin_port = 0;
    assert(bind(socketFile, reinterpret_cast<sockaddr*>(&address), sizeof(address)) == 0);
    socklen_t length = sizeof(address);
    assert(getsockname(socketFile, reinterpret_cast<sockaddr*>(&address), &length) == 0);
    close(socketFile);
    return ntohs(address.sin_port);
}

void sendPacket(int sender, std::uint16_t port, const std::vector<std::uint8_t>& payload) {
    sockaddr_in destination{};
    destination.sin_family = AF_INET;
    destination.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    destination.sin_port = htons(port);
    const auto count = sendto(
        sender,
        payload.data(),
        payload.size(),
        0,
        reinterpret_cast<sockaddr*>(&destination),
        sizeof(destination)
    );
    assert(count == static_cast<ssize_t>(payload.size()));
}

}  // namespace

int main() {
    const std::uint16_t port = freePort();
    hesai::UdpReceiver receiver(port);
    receiver.start();
    const int sender = socket(AF_INET, SOCK_DGRAM, 0);
    assert(sender >= 0);

    const std::pair<std::uint16_t, std::uint16_t> azimuths[] = {
        {25000, 26000}, {27000, 8300}, {10000, 20000},
        {27000, 8300}, {10000, 20000}, {27000, 8300},
    };
    for (std::uint32_t index = 0; index < 6; ++index) {
        sendPacket(sender, port, hesai::test::makePacket(
            azimuths[index].first,
            azimuths[index].second,
            1000,
            42,
            600,
            0,
            index
        ));
    }

    std::shared_ptr<const hesai::CompletedFrame> frame;
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    while (!frame && std::chrono::steady_clock::now() < deadline) {
        frame = receiver.takeLatestFrame();
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    assert(frame);
    assert(frame->points.size() == 4 * 127);
    assert(!receiver.takeLatestFrame());
    const auto statistics = receiver.statistics();
    assert(statistics.receivedPackets == 6);
    assert(statistics.parsedPackets == 6);
    assert(statistics.completedFrames == 2);
    assert(statistics.uiReplaced == 1);
    assert(statistics.socketReceiveBufferBytes > 0);

    receiver.stop();
    close(sender);
    std::cout << "HostUdpReceiverTests passed\n";
}
