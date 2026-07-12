#include "FrameAssembler.hpp"

#include <iterator>
#include <utility>

namespace hesai {

namespace {

constexpr std::uint32_t kMaximumOutOfOrderDistance = 1024U;

}  // namespace

std::optional<CompletedFrame> FrameAssembler::add(ParsedPacket packet) {
    if (hasSequence_) {
        const std::uint32_t sequenceDelta = packet.sequence - lastSequence_;
        if (sequenceDelta == 0U) {
            return std::nullopt;
        }
        if (sequenceDelta >= 0x80000000U) {
            const std::uint32_t backwardDistance = lastSequence_ - packet.sequence;
            if (backwardDistance <= kMaximumOutOfOrderDistance) {
                return std::nullopt;
            }
            if (synchronized_ && !currentPoints_.empty()) {
                ++statistics_.droppedScans;
            }
            currentPoints_.clear();
            lastAzimuth_ = 0;
            hasLastAzimuth_ = false;
            synchronized_ = false;
            currentValid_ = true;
            statistics_.currentFrameBlocks = 0;
        } else if (sequenceDelta > 1U) {
            statistics_.sequenceGaps += sequenceDelta - 1U;
            if (synchronized_) {
                currentValid_ = false;
            }
        }
    }
    lastSequence_ = packet.sequence;
    hasSequence_ = true;

    std::optional<CompletedFrame> completed;
    for (auto& block : packet.blocks) {
        const bool wrapped = hasLastAzimuth_ && block.azimuth + 180.0F < lastAzimuth_;
        if (wrapped) {
            if (synchronized_) {
                if (currentValid_ && !currentPoints_.empty()) {
                    completed = CompletedFrame{
                        std::move(currentPoints_),
                        statistics_.currentFrameBlocks,
                    };
                    ++statistics_.completedFrames;
                    statistics_.latestFrameBlocks = completed->blockCount;
                } else if (!currentValid_) {
                    ++statistics_.droppedScans;
                }
            }
            currentPoints_.clear();
            currentPoints_.reserve(256000);
            statistics_.currentFrameBlocks = 0;
            currentValid_ = true;
            synchronized_ = true;
        }

        lastAzimuth_ = block.azimuth;
        hasLastAzimuth_ = true;
        if (!synchronized_) {
            continue;
        }
        currentPoints_.insert(
            currentPoints_.end(),
            std::make_move_iterator(block.points.begin()),
            std::make_move_iterator(block.points.end())
        );
        ++statistics_.currentFrameBlocks;
    }
    return completed;
}

void FrameAssembler::reset() {
    currentPoints_.clear();
    lastAzimuth_ = 0;
    hasLastAzimuth_ = false;
    synchronized_ = false;
    currentValid_ = true;
    hasSequence_ = false;
    lastSequence_ = 0;
    statistics_ = {};
}

FrameStatistics FrameAssembler::statistics() const {
    return statistics_;
}

}  // namespace hesai
