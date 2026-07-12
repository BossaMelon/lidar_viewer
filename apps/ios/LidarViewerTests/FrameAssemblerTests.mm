#import <XCTest/XCTest.h>

#include "../LidarViewer/Core/FrameAssembler.hpp"
#include "../LidarViewer/Core/P128Parser.hpp"
#include "P128PacketFixture.hpp"

namespace {

hesai::ParsedPacket parsePacket(
    hesai::P128Parser& parser,
    std::uint16_t first,
    std::uint16_t second,
    std::uint32_t sequence
) {
    const auto bytes = hesai::test::makePacket(first, second, 1000, 42, 600, 0, sequence);
    return parser.parse(bytes.data(), bytes.size(), static_cast<float>(sequence) * 0.01F);
}

}  // namespace

@interface FrameAssemblerTests : XCTestCase
@end


@implementation FrameAssemblerTests

- (void)testDropsInitialPartialScanAndPublishesEveryPoint {
    hesai::P128Parser parser;
    hesai::FrameAssembler assembler;
    XCTAssertFalse(assembler.add(parsePacket(parser, 25000, 26000, 0)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 1)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 10000, 20000, 2)).has_value());
    const auto frame = assembler.add(parsePacket(parser, 27000, 8300, 3));
    XCTAssertTrue(frame.has_value());
    XCTAssertEqual(frame->points.size(), 4u * 127u);
    XCTAssertEqual(frame->blockCount, 4u);
}

- (void)testSequenceGapInvalidatesCurrentScan {
    hesai::P128Parser parser;
    hesai::FrameAssembler assembler;
    XCTAssertFalse(assembler.add(parsePacket(parser, 25000, 26000, 10)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 11)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 10000, 20000, 13)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 14)).has_value());
    XCTAssertEqual(assembler.statistics().sequenceGaps, 1u);
    XCTAssertEqual(assembler.statistics().droppedScans, 1u);
}

- (void)testDuplicateAndOutOfOrderPacketsAreIgnored {
    hesai::P128Parser parser;
    hesai::FrameAssembler assembler;
    XCTAssertFalse(assembler.add(parsePacket(parser, 25000, 26000, 10)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 11)).has_value());

    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 11)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 10)).has_value());
    XCTAssertEqual(assembler.statistics().sequenceGaps, 0u);
    XCTAssertEqual(assembler.statistics().currentFrameBlocks, 1u);

    XCTAssertFalse(assembler.add(parsePacket(parser, 10000, 20000, 12)).has_value());
    const auto frame = assembler.add(parsePacket(parser, 27000, 8300, 13));
    XCTAssertTrue(frame.has_value());
    XCTAssertEqual(frame->blockCount, 4u);
}

- (void)testSequenceGapCountsMissingPackets {
    hesai::P128Parser parser;
    hesai::FrameAssembler assembler;
    XCTAssertFalse(assembler.add(parsePacket(parser, 25000, 26000, 20)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 21)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 10000, 20000, 25)).has_value());
    XCTAssertEqual(assembler.statistics().sequenceGaps, 3u);
}

- (void)testLargeBackwardSequenceJumpResynchronizesAfterSensorRestart {
    hesai::P128Parser parser;
    hesai::FrameAssembler assembler;
    XCTAssertFalse(assembler.add(parsePacket(parser, 25000, 26000, 99998)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 99999)).has_value());

    XCTAssertFalse(assembler.add(parsePacket(parser, 10000, 20000, 0)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 27000, 8300, 1)).has_value());
    XCTAssertFalse(assembler.add(parsePacket(parser, 10000, 20000, 2)).has_value());
    const auto frame = assembler.add(parsePacket(parser, 27000, 8300, 3));

    XCTAssertTrue(frame.has_value());
    XCTAssertEqual(frame->blockCount, 4u);
    XCTAssertEqual(assembler.statistics().droppedScans, 1u);
}

@end
