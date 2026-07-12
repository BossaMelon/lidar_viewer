#include "../HesaiViewer/Core/P128Parser.hpp"
#include "P128PacketFixture.hpp"

#include <cassert>
#include <cmath>
#include <iostream>

int main() {
    hesai::P128Parser parser;
    const auto payload = hesai::test::makePacket();
    const auto packet = parser.parse(payload.data(), payload.size());

    assert(payload.size() == 861);
    assert(packet.sequence == 0);
    assert(packet.blocks.size() == 2);
    assert(packet.blocks[0].points.size() == 127);
    assert(sizeof(hesai::PointXYZI) == 20);
    assert(std::fabs(packet.blocks[0].points[0].intensity - 42.0F) < 0.001F);
    assert(std::fabs(packet.blocks[0].points[0].x - 0.888F) < 0.05F);

    const auto uncompensatedBytes = hesai::test::makePacket(1000, 1100, 1000, 42, 0);
    const auto compensatedBytes = hesai::test::makePacket(1000, 1100, 1000, 42, 600);
    const auto uncompensated = parser.parse(uncompensatedBytes.data(), uncompensatedBytes.size());
    const auto compensated = parser.parse(compensatedBytes.data(), compensatedBytes.size());
    assert(std::fabs(compensated.blocks[0].points[0].x - uncompensated.blocks[0].points[0].x) > 1e-7F);

    const auto stateZeroBytes = hesai::test::makePacket(1000, 1100, 1000, 42, 600, 0x00);
    const auto stateOneBytes = hesai::test::makePacket(1000, 1100, 1000, 42, 600, 0x40);
    const auto stateZero = parser.parse(stateZeroBytes.data(), stateZeroBytes.size());
    const auto stateOne = parser.parse(stateOneBytes.data(), stateOneBytes.size());
    assert(std::fabs(stateOne.blocks[0].points[0].x - stateZero.blocks[0].points[0].x) > 1e-7F);

    auto statusCodes = payload;
    for (std::size_t block = 0; block < 2; ++block) {
        const std::size_t channelsStart = 12 + block * (2 + 128 * 3) + 2;
        for (std::size_t channel = 0; channel < 5; ++channel) {
            const std::uint16_t code[] = {0, 1, 2, 3, 74};
            const std::size_t offset = channelsStart + channel * 3;
            statusCodes[offset] = static_cast<std::uint8_t>(code[channel]);
            statusCodes[offset + 1] = 0;
        }
        const std::size_t minimumOffset = channelsStart + 5 * 3;
        statusCodes[minimumOffset] = 75;
        statusCodes[minimumOffset + 1] = 0;
    }
    const auto statusPacket = parser.parse(statusCodes.data(), statusCodes.size());
    assert(statusPacket.blocks[0].points.size() == 122);

    auto invalid = payload;
    invalid[3] = 3;
    bool rejected = false;
    try {
        (void)parser.parse(invalid.data(), invalid.size());
    } catch (const hesai::ParseError&) {
        rejected = true;
    }
    assert(rejected);

    std::cout << "HostP128CoreTests passed\n";
}
