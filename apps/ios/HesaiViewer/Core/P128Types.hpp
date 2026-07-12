#pragma once

#include <cstdint>
#include <stdexcept>
#include <vector>

namespace hesai {

struct PointXYZI {
    float x;
    float y;
    float z;
    float intensity;
    float timestamp;
};

static_assert(sizeof(PointXYZI) == 20, "Metal vertices must remain tightly packed");

struct ParsedBlock {
    float azimuth;
    std::vector<PointXYZI> points;
};

struct ParsedPacket {
    std::uint32_t sequence;
    std::vector<ParsedBlock> blocks;
};

struct CompletedFrame {
    std::vector<PointXYZI> points;
    std::uint64_t blockCount;
};

struct FrameStatistics {
    std::uint64_t completedFrames = 0;
    std::uint64_t latestFrameBlocks = 0;
    std::uint64_t currentFrameBlocks = 0;
    std::uint64_t sequenceGaps = 0;
    std::uint64_t droppedScans = 0;
};

class ParseError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

}  // namespace hesai
