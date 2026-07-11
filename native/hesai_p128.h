#pragma once

#include <cstdint>
#include <vector>


namespace hesai_p128
{
    struct ScanPacket
    {
        std::vector<std::uint8_t> header;
        std::vector<std::uint8_t> data;
    };

    struct PointXYZIT
    {
        float x;
        float y;
        float z;
        float intensity;
        std::uint16_t ring;
        float distance;
        float azimuth;
        float elevation;
    };

    class Converter
    {
    public:
        Converter() = default;
        ~Converter() = default;

        void setup();

        void unpack(const ScanPacket &pkt, std::vector<PointXYZIT> &pc);

    private:
        float elev_angle_[128];
        float azimuth_offset_[128];

        std::vector<float> sin_rot_table_;
        std::vector<float> cos_rot_table_;
    };
} // namespace hesai_p128
