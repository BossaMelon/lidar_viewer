#include "../LidarViewer/Core/P128Parser.hpp"
#include "P128PacketFixture.hpp"

#include <chrono>
#include <cstdlib>
#include <iostream>

int main() {
    hesai::P128Parser parser;
    const auto payload = hesai::test::makePacket(1000, 1100, 1000, 42, 600);
    constexpr int kPackets = 10000;
    const auto start = std::chrono::steady_clock::now();
    for (int index = 0; index < kPackets; ++index) {
        const auto parsed = parser.parse(payload.data(), payload.size());
        if (parsed.blocks.size() != 2) {
            return EXIT_FAILURE;
        }
    }
    const double seconds = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - start
    ).count();
    const double packetsPerSecond = static_cast<double>(kPackets) / seconds;
    std::cout << "P128 parser: " << packetsPerSecond << " packets/s\n";
    return packetsPerSecond >= 10000 ? EXIT_SUCCESS : EXIT_FAILURE;
}
