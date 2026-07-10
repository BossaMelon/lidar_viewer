#import <XCTest/XCTest.h>

#include "../HesaiViewer/Core/P128Parser.hpp"
#include "P128PacketFixture.hpp"

@interface P128ParserTests : XCTestCase
@end

@implementation P128ParserTests

- (void)testParsesProtocol14XYZITPacket {
    hesai::P128Parser parser;
    const auto payload = hesai::test::makePacket();
    const auto packet = parser.parse(payload.data(), payload.size(), 0.25F);

    XCTAssertEqual(payload.size(), 861u);
    XCTAssertEqual(packet.blocks.size(), 2u);
    XCTAssertEqual(packet.blocks[0].points.size(), 127u);
    XCTAssertEqual(sizeof(hesai::PointXYZI), 20u);
    XCTAssertEqualWithAccuracy(packet.blocks[0].points[0].intensity, 42.0F, 0.001F);
    XCTAssertEqualWithAccuracy(packet.blocks[0].points[0].timestamp, 0.25F, 0.0001F);
}

- (void)testRejectsWrongProtocolVersion {
    hesai::P128Parser parser;
    auto payload = hesai::test::makePacket();
    payload[3] = 3;
    XCTAssertThrowsSpecific(parser.parse(payload.data(), payload.size()), hesai::ParseError);
}

@end

