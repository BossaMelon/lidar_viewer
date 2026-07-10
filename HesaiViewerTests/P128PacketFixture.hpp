#pragma once

#include <cstdint>
#include <vector>

namespace hesai::test {

inline void appendU16(std::vector<std::uint8_t>& bytes, std::uint16_t value) {
    bytes.push_back(static_cast<std::uint8_t>(value & 0xffU));
    bytes.push_back(static_cast<std::uint8_t>(value >> 8U));
}

inline void writeU32(std::vector<std::uint8_t>& bytes, std::size_t offset, std::uint32_t value) {
    for (std::size_t index = 0; index < 4; ++index) {
        bytes[offset + index] = static_cast<std::uint8_t>(value >> (index * 8U));
    }
}

inline std::vector<std::uint8_t> makePacket(
    std::uint16_t firstAzimuth = 1000,
    std::uint16_t secondAzimuth = 1100,
    std::uint16_t distance = 1000,
    std::uint8_t intensity = 42,
    std::uint16_t motorSpeed = 0,
    std::uint8_t azimuthStateHigh = 0,
    std::uint32_t sequence = 0
) {
    std::vector<std::uint8_t> payload{
        0xee, 0xff, 1, 4, 0, 0, 128, 2, 0, 4, 2, 0x07,
    };
    for (const std::uint16_t azimuth : {firstAzimuth, secondAzimuth}) {
        appendU16(payload, azimuth);
        for (std::uint16_t channel = 0; channel < 128; ++channel) {
            appendU16(payload, channel == 7 ? 0 : static_cast<std::uint16_t>(distance + channel));
            payload.push_back(static_cast<std::uint8_t>(intensity + channel));
        }
    }
    payload.insert(payload.end(), 4 + 17, 0);
    const std::size_t tailStart = payload.size();
    payload.insert(payload.end(), 56, 0);
    payload[tailStart + 10] = azimuthStateHigh;
    payload[tailStart + 12] = 0x37;
    payload[tailStart + 13] = static_cast<std::uint8_t>(motorSpeed & 0xffU);
    payload[tailStart + 14] = static_cast<std::uint8_t>(motorSpeed >> 8U);
    payload[tailStart + 25] = 0x42;
    writeU32(payload, tailStart + 26, sequence);
    return payload;
}

}  // namespace hesai::test

