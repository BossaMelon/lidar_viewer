#pragma once

#include "P128Types.hpp"

#include <cstddef>
#include <cstdint>

namespace hesai {

class P128Parser {
public:
    ParsedPacket parse(
        const std::uint8_t* payload,
        std::size_t payloadSize,
        float receiveTimestamp = 0
    ) const;
};

}  // namespace hesai
