#include "../LidarViewer/Core/FrameAssembler.hpp"
#include "../LidarViewer/Core/P128Parser.hpp"
#include "P128PacketFixture.hpp"

#include <cassert>
#include <iostream>

namespace {

hesai::ParsedPacket parse(
    hesai::P128Parser& parser,
    std::uint16_t first,
    std::uint16_t second,
    std::uint32_t sequence
) {
    const auto bytes = hesai::test::makePacket(first, second, 1000, 42, 600, 0, sequence);
    return parser.parse(bytes.data(), bytes.size());
}

}  // namespace

int main() {
    hesai::P128Parser parser;
    hesai::FrameAssembler assembler;

    assert(!assembler.add(parse(parser, 25000, 26000, 0)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 1)).has_value());
    assert(!assembler.add(parse(parser, 10000, 20000, 2)).has_value());
    const auto frame = assembler.add(parse(parser, 27000, 8300, 3));
    assert(frame.has_value());
    assert(frame->points.size() == 4 * 127);
    assert(frame->blockCount == 4);
    assert(assembler.statistics().completedFrames == 1);

    assembler.reset();
    assert(!assembler.add(parse(parser, 25000, 26000, 10)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 11)).has_value());
    assert(!assembler.add(parse(parser, 10000, 20000, 13)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 14)).has_value());
    assert(assembler.statistics().sequenceGaps == 1);
    assert(assembler.statistics().droppedScans == 1);

    assembler.reset();
    assert(!assembler.add(parse(parser, 25000, 26000, 20)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 21)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 21)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 20)).has_value());
    assert(assembler.statistics().currentFrameBlocks == 1);
    assert(!assembler.add(parse(parser, 10000, 20000, 25)).has_value());
    assert(assembler.statistics().sequenceGaps == 3);

    assembler.reset();
    assert(!assembler.add(parse(parser, 25000, 26000, 99998)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 99999)).has_value());
    assert(!assembler.add(parse(parser, 10000, 20000, 0)).has_value());
    assert(!assembler.add(parse(parser, 27000, 8300, 1)).has_value());
    assert(!assembler.add(parse(parser, 10000, 20000, 2)).has_value());
    const auto restartedFrame = assembler.add(parse(parser, 27000, 8300, 3));
    assert(restartedFrame.has_value());
    assert(restartedFrame->blockCount == 4);
    assert(assembler.statistics().droppedScans == 1);

    std::cout << "HostFrameAssemblerTests passed\n";
}
