#include "P128Parser.hpp"

#include "P128Converter.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace hesai {
namespace {

constexpr std::size_t kChannels = 128;
constexpr std::size_t kHeaderSize = 12;
constexpr std::size_t kChannelUnitSize = 3;
constexpr std::uint16_t kMinValidDistanceRaw = 75;
constexpr std::size_t kBodyCrcSize = 4;
constexpr std::size_t kFunctionalSafetySize = 17;
constexpr std::size_t kImuSize = 22;
constexpr std::size_t kBaseTailSize = 34;
constexpr std::size_t kSignatureSize = 32;

struct PacketLayout {
    std::size_t measurementsEnd;
    std::uint32_t sequence;
    std::uint8_t converterModeState;
    std::uint16_t motorSpeed;
};

std::uint16_t readU16(const std::uint8_t* data) {
    return static_cast<std::uint16_t>(
        static_cast<std::uint16_t>(data[0]) |
        static_cast<std::uint16_t>(static_cast<std::uint16_t>(data[1]) << 8U)
    );
}

std::uint32_t readU32(const std::uint8_t* data) {
    return static_cast<std::uint32_t>(data[0]) |
        (static_cast<std::uint32_t>(data[1]) << 8U) |
        (static_cast<std::uint32_t>(data[2]) << 16U) |
        (static_cast<std::uint32_t>(data[3]) << 24U);
}

PacketLayout parseLayout(const std::uint8_t* payload, std::size_t size) {
    if (payload == nullptr || size < kHeaderSize || payload[0] != 0xee || payload[1] != 0xff) {
        throw ParseError("invalid P128 UDP header");
    }
    if (payload[2] != 1 || payload[3] != 4) {
        throw ParseError("only P128 UDP protocol version 1.4 is supported");
    }
    if (payload[6] != kChannels || payload[7] != 2 || payload[9] != 4) {
        throw ParseError("unsupported P128 channel, block, or distance-unit layout");
    }

    const std::uint8_t flags = payload[11];
    if ((flags & 0x01U) == 0) {
        throw ParseError("P128 UDP sequence field is required");
    }
    const std::size_t measurementsEnd =
        kHeaderSize + static_cast<std::size_t>(payload[7]) * (2 + kChannels * kChannelUnitSize);
    const std::size_t tailStart = measurementsEnd + kBodyCrcSize +
        ((flags & 0x04U) != 0 ? kFunctionalSafetySize : 0);
    const std::size_t expectedSize = tailStart + kBaseTailSize +
        ((flags & 0x02U) != 0 ? kImuSize : 0) +
        ((flags & 0x08U) != 0 ? kSignatureSize : 0);
    if (size != expectedSize) {
        throw ParseError("P128 UDP payload length does not match protocol flags");
    }

    const std::uint8_t* tail = payload + tailStart;
    return PacketLayout{
        measurementsEnd,
        readU32(tail + 26),
        static_cast<std::uint8_t>((tail[10] & 0xf0U) | (tail[11] & 0x03U)),
        readU16(tail + 13),
    };
}

hesai_p128::Converter& converter() {
    struct Holder {
        Holder() { value.setup(); }
        hesai_p128::Converter value;
    };
    thread_local Holder holder;
    return holder.value;
}

}  // namespace

ParsedPacket P128Parser::parse(
    const std::uint8_t* payload,
    std::size_t payloadSize,
    float receiveTimestamp
) const {
    const PacketLayout layout = parseLayout(payload, payloadSize);
    const std::size_t blockCount = payload[7];

    hesai_p128::ScanPacket scan;
    scan.header.resize(44, 0);
    std::copy(payload, payload + 8, scan.header.begin());
    scan.header[40] = layout.converterModeState;
    scan.header[42] = static_cast<std::uint8_t>(layout.motorSpeed & 0xffU);
    scan.header[43] = static_cast<std::uint8_t>(layout.motorSpeed >> 8U);
    scan.data.insert(scan.data.end(), payload + kHeaderSize, payload + layout.measurementsEnd);

    std::size_t scanOffset = 0;
    for (std::size_t block = 0; block < blockCount; ++block) {
        scanOffset += 2;
        for (std::size_t channel = 0; channel < kChannels; ++channel) {
            if (readU16(scan.data.data() + scanOffset) < kMinValidDistanceRaw) {
                scan.data[scanOffset] = 0;
                scan.data[scanOffset + 1] = 0;
            }
            scanOffset += kChannelUnitSize;
        }
    }

    std::vector<hesai_p128::PointXYZI> converted;
    converted.reserve(blockCount * kChannels);
    converter().unpack(scan, converted);

    ParsedPacket result{layout.sequence, {}};
    result.blocks.reserve(blockCount);
    std::size_t payloadOffset = kHeaderSize;
    std::size_t convertedIndex = 0;
    for (std::size_t block = 0; block < blockCount; ++block) {
        ParsedBlock parsed{static_cast<float>(readU16(payload + payloadOffset)) * 0.01F, {}};
        parsed.points.reserve(kChannels);
        payloadOffset += 2;
        for (std::size_t channel = 0; channel < kChannels; ++channel) {
            const std::uint16_t rawDistance = readU16(payload + payloadOffset);
            const std::uint8_t intensity = payload[payloadOffset + 2];
            payloadOffset += kChannelUnitSize;
            if (rawDistance < kMinValidDistanceRaw) {
                continue;
            }
            if (convertedIndex >= converted.size()) {
                throw ParseError("P128 converter returned too few points");
            }
            const auto& point = converted[convertedIndex++];
            parsed.points.push_back(PointXYZI{
                point.x,
                point.y,
                point.z,
                static_cast<float>(intensity),
                receiveTimestamp,
            });
        }
        result.blocks.push_back(std::move(parsed));
    }
    if (convertedIndex != converted.size()) {
        throw ParseError("P128 converter returned too many points");
    }
    return result;
}

}  // namespace hesai
