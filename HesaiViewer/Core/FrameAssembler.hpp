#pragma once

#include "P128Types.hpp"

#include <cstdint>
#include <optional>
#include <vector>

namespace hesai {

class FrameAssembler {
public:
    std::optional<CompletedFrame> add(ParsedPacket packet);
    void reset();
    FrameStatistics statistics() const;

private:
    std::vector<PointXYZI> currentPoints_;
    float lastAzimuth_ = 0;
    bool hasLastAzimuth_ = false;
    bool synchronized_ = false;
    bool currentValid_ = true;
    bool hasSequence_ = false;
    std::uint32_t lastSequence_ = 0;
    FrameStatistics statistics_;
};

}  // namespace hesai

