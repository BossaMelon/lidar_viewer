#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>

#include <hesai_p128.h>

#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace py = pybind11;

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

struct PointXYZIT {
    float x;
    float y;
    float z;
    std::uint8_t intensity;
    double timestamp;
    std::uint16_t ring;
    float distance;
    float azimuth;
    float elevation;
};

struct ParsedBlock {
    float azimuth;
    std::vector<PointXYZIT> points;
};

struct PacketLayout {
    std::size_t measurements_end;
    std::size_t tail_start;
    std::uint32_t sequence;
    std::uint8_t converter_mode_state;
    std::uint16_t motor_speed;
};

hesai_p128::Converter &p128_converter() {
    struct ConverterHolder {
        ConverterHolder() { converter.setup(); }
        hesai_p128::Converter converter;
    };
    thread_local ConverterHolder holder;
    return holder.converter;
}

std::uint16_t read_u16_le(const std::uint8_t *data) {
    return static_cast<std::uint16_t>(data[0]) |
           (static_cast<std::uint16_t>(data[1]) << 8U);
}

std::uint32_t read_u32_le(const std::uint8_t *data) {
    return static_cast<std::uint32_t>(data[0]) |
           (static_cast<std::uint32_t>(data[1]) << 8U) |
           (static_cast<std::uint32_t>(data[2]) << 16U) |
           (static_cast<std::uint32_t>(data[3]) << 24U);
}

PacketLayout parse_packet_layout(const std::uint8_t *payload, std::size_t payload_size) {
    if (payload_size < kHeaderSize || payload[0] != 0xEE || payload[1] != 0xFF) {
        throw std::invalid_argument("invalid P128 UDP header");
    }
    if (payload[2] != 1 || payload[3] != 4) {
        throw std::invalid_argument("only P128 UDP protocol version 1.4 is supported");
    }
    if (payload[6] != kChannels || payload[7] != 2 || payload[9] != 4) {
        throw std::invalid_argument("unsupported P128 channel, block, or distance-unit layout");
    }

    const std::uint8_t flags = payload[11];
    if ((flags & 0x01U) == 0) {
        throw std::invalid_argument("P128 UDP sequence flag is required for complete-frame validation");
    }
    const std::size_t measurements_end =
        kHeaderSize + static_cast<std::size_t>(payload[7]) * (2 + kChannels * kChannelUnitSize);
    const std::size_t functional_safety_size = (flags & 0x04U) ? kFunctionalSafetySize : 0;
    const std::size_t imu_size = (flags & 0x02U) ? kImuSize : 0;
    const std::size_t signature_size = (flags & 0x08U) ? kSignatureSize : 0;
    const std::size_t tail_start = measurements_end + kBodyCrcSize + functional_safety_size;
    const std::size_t expected_size =
        tail_start + kBaseTailSize + imu_size + signature_size;
    if (payload_size != expected_size) {
        throw std::invalid_argument("P128 UDP payload length does not match protocol flags");
    }

    const std::uint8_t *tail = payload + tail_start;
    const std::uint8_t converter_mode_state =
        static_cast<std::uint8_t>((tail[10] & 0xF0U) | (tail[11] & 0x03U));
    return PacketLayout{
        measurements_end,
        tail_start,
        read_u32_le(tail + 26),
        converter_mode_state,
        read_u16_le(tail + 13),
    };
}

std::vector<ParsedBlock> parse_packet_blocks(
    const std::uint8_t *payload,
    std::size_t payload_size,
    double timestamp,
    std::uint32_t *sequence = nullptr
) {
    const PacketLayout layout = parse_packet_layout(payload, payload_size);
    const std::size_t channel_count = payload[6];
    const std::size_t block_count = payload[7];
    if (sequence != nullptr) {
        *sequence = layout.sequence;
    }

    hesai_p128::ScanPacket packet{};
    packet.header.resize(44, 0);
    std::copy(payload, payload + 8, packet.header.begin());
    packet.header[40] = layout.converter_mode_state;
    packet.header[42] = static_cast<std::uint8_t>(layout.motor_speed & 0xFFU);
    packet.header[43] = static_cast<std::uint8_t>(layout.motor_speed >> 8U);
    packet.data.insert(packet.data.end(), payload + kHeaderSize, payload + layout.measurements_end);

    std::size_t packet_data_offset = 0;
    for (std::size_t block = 0; block < block_count; ++block) {
        packet_data_offset += 2;
        for (std::size_t channel = 0; channel < channel_count; ++channel) {
            if (read_u16_le(packet.data.data() + packet_data_offset) < kMinValidDistanceRaw) {
                packet.data[packet_data_offset] = 0;
                packet.data[packet_data_offset + 1] = 0;
            }
            packet_data_offset += kChannelUnitSize;
        }
    }

    std::vector<hesai_p128::PointXYZIT> converted;
    converted.reserve(block_count * channel_count);
    p128_converter().unpack(packet, converted);

    std::vector<ParsedBlock> blocks;
    blocks.reserve(block_count);
    std::size_t offset = kHeaderSize;
    std::size_t converted_index = 0;
    for (std::size_t block = 0; block < block_count; ++block) {
        const float base_azimuth = static_cast<float>(read_u16_le(payload + offset)) * 0.01F;
        offset += 2;
        ParsedBlock parsed_block{base_azimuth, {}};
        parsed_block.points.reserve(channel_count);

        for (std::size_t channel = 0; channel < channel_count; ++channel) {
            const std::uint16_t raw_distance = read_u16_le(payload + offset);
            const std::uint8_t intensity = payload[offset + 2];
            offset += kChannelUnitSize;
            if (raw_distance < kMinValidDistanceRaw) {
                continue;
            }
            if (converted_index >= converted.size()) {
                throw std::runtime_error("P128 converter returned fewer points than the packet contains");
            }
            const hesai_p128::PointXYZIT &point = converted[converted_index++];
            parsed_block.points.push_back(PointXYZIT{
                point.x,
                point.y,
                point.z,
                intensity,
                timestamp,
                point.ring,
                point.distance,
                point.azimuth,
                point.elevation,
            });
        }
        blocks.push_back(std::move(parsed_block));
    }
    if (converted_index != converted.size()) {
        throw std::runtime_error("P128 converter returned more points than the packet contains");
    }
    return blocks;
}

std::vector<PointXYZIT> parse_packet_points(
    const std::uint8_t *payload,
    std::size_t payload_size,
    double timestamp
) {
    std::vector<ParsedBlock> blocks = parse_packet_blocks(payload, payload_size, timestamp);
    std::vector<PointXYZIT> points;
    points.reserve(blocks.size() * kChannels);
    for (auto &block : blocks) {
        points.insert(
            points.end(),
            std::make_move_iterator(block.points.begin()),
            std::make_move_iterator(block.points.end())
        );
    }
    return points;
}

py::array_t<PointXYZIT> to_numpy(const std::vector<PointXYZIT> &points) {
    py::array_t<PointXYZIT> result(points.size());
    if (!points.empty()) {
        std::memcpy(result.mutable_data(), points.data(), points.size() * sizeof(PointXYZIT));
    }
    return result;
}

py::array_t<PointXYZIT> parse_packet(const py::bytes &payload_bytes, double timestamp) {
    const std::string payload = payload_bytes;
    const auto *data = reinterpret_cast<const std::uint8_t *>(payload.data());
    return to_numpy(parse_packet_points(data, payload.size(), timestamp));
}

struct CompletedFrame {
    std::vector<PointXYZIT> points;
    std::uint64_t blocks;
};

class FrameAccumulator {
public:
    std::optional<CompletedFrame> add_blocks(std::vector<ParsedBlock> blocks) {
        std::vector<PointXYZIT> completed;
        std::uint64_t completed_blocks = 0;

        for (auto &block : blocks) {
            const bool wrapped = has_last_azimuth_ && block.azimuth + 180.0F < last_azimuth_;
            if (wrapped) {
                if (synchronized_) {
                    if (current_valid_ && !current_points_.empty()) {
                        completed = std::move(current_points_);
                        completed_blocks = current_blocks_;
                        ++completed_frames_;
                    } else if (!current_valid_) {
                        ++dropped_incomplete_frames_;
                    }
                }
                current_points_.clear();
                current_points_.reserve(256000);
                current_blocks_ = 0;
                current_valid_ = true;
                synchronized_ = true;
            }
            last_azimuth_ = block.azimuth;
            has_last_azimuth_ = true;
            if (!synchronized_) {
                continue;
            }
            current_points_.insert(
                current_points_.end(),
                std::make_move_iterator(block.points.begin()),
                std::make_move_iterator(block.points.end())
            );
            ++current_blocks_;
        }

        if (completed_blocks == 0) {
            return std::nullopt;
        }
        latest_frame_blocks_ = completed_blocks;
        return CompletedFrame{std::move(completed), completed_blocks};
    }

    void invalidate_current_frame() {
        if (synchronized_) {
            current_valid_ = false;
        }
    }

    void reset() {
        current_points_.clear();
        last_azimuth_ = 0.0F;
        has_last_azimuth_ = false;
        synchronized_ = false;
        current_valid_ = true;
        completed_frames_ = 0;
        current_blocks_ = 0;
        latest_frame_blocks_ = 0;
        dropped_incomplete_frames_ = 0;
    }

    std::uint64_t completed_frames() const { return completed_frames_; }
    std::uint64_t latest_frame_blocks() const { return latest_frame_blocks_; }
    std::uint64_t current_frame_blocks() const { return current_blocks_; }
    std::uint64_t dropped_incomplete_frames() const { return dropped_incomplete_frames_; }

private:
    std::vector<PointXYZIT> current_points_;
    float last_azimuth_ = 0.0F;
    bool has_last_azimuth_ = false;
    bool synchronized_ = false;
    bool current_valid_ = true;
    std::uint64_t completed_frames_ = 0;
    std::uint64_t current_blocks_ = 0;
    std::uint64_t latest_frame_blocks_ = 0;
    std::uint64_t dropped_incomplete_frames_ = 0;
};

class FrameAssembler {
public:
    py::object add_packet(const py::bytes &payload_bytes, double timestamp) {
        const std::string payload = payload_bytes;
        const auto *data = reinterpret_cast<const std::uint8_t *>(payload.data());
        auto completed = accumulator_.add_blocks(parse_packet_blocks(data, payload.size(), timestamp));
        if (!completed) {
            return py::none();
        }
        return to_numpy(completed->points);
    }

    py::dict stats() const {
        py::dict result;
        result["completed_frames"] = accumulator_.completed_frames();
        result["latest_frame_blocks"] = accumulator_.latest_frame_blocks();
        result["current_frame_blocks"] = accumulator_.current_frame_blocks();
        result["dropped_incomplete_frames"] = accumulator_.dropped_incomplete_frames();
        return result;
    }

private:
    FrameAccumulator accumulator_;
};

class Receiver {
public:
    explicit Receiver(int port)
        : port_(port) {
        if (port_ < 1 || port_ > 65535) {
            throw std::invalid_argument("UDP port must be in range 1..65535");
        }
    }

    ~Receiver() { stop(); }

    void start() {
        if (running_) {
            return;
        }
        (void)p128_converter();
        reset_session();

        socket_fd_ = socket(AF_INET, SOCK_DGRAM, 0);
        if (socket_fd_ < 0) {
            throw std::runtime_error("failed to create UDP socket");
        }
        const int reuse = 1;
        setsockopt(socket_fd_, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
        const int requested_buffer = 4 * 1024 * 1024;
        setsockopt(socket_fd_, SOL_SOCKET, SO_RCVBUF, &requested_buffer, sizeof(requested_buffer));
        socklen_t buffer_size_length = sizeof(receive_buffer_bytes_);
        getsockopt(
            socket_fd_,
            SOL_SOCKET,
            SO_RCVBUF,
            &receive_buffer_bytes_,
            &buffer_size_length
        );
        const timeval timeout{0, 200000};
        setsockopt(socket_fd_, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));

        sockaddr_in bind_address{};
        bind_address.sin_family = AF_INET;
        bind_address.sin_port = htons(static_cast<std::uint16_t>(port_));
        bind_address.sin_addr.s_addr = htonl(INADDR_ANY);
        if (bind(socket_fd_, reinterpret_cast<sockaddr *>(&bind_address), sizeof(bind_address)) != 0) {
            close(socket_fd_);
            socket_fd_ = -1;
            throw std::runtime_error("failed to bind UDP socket");
        }

        running_ = true;
        receive_thread_ = std::thread(&Receiver::run, this);
    }

    void stop() {
        if (!running_.exchange(false)) {
            return;
        }
        if (receive_thread_.joinable()) {
            receive_thread_.join();
        }
        if (socket_fd_ >= 0) {
            close(socket_fd_);
            socket_fd_ = -1;
        }
    }

    py::object latest_frame() {
        std::vector<PointXYZIT> frame;
        {
            std::lock_guard<std::mutex> lock(latest_mutex_);
            if (!latest_available_) {
                return py::none();
            }
            frame = std::move(latest_points_);
            latest_available_ = false;
        }
        return to_numpy(frame);
    }

    py::dict stats() const {
        py::dict result;
        result["received_packets"] = received_packets_.load();
        result["parsed_packets"] = parsed_packets_.load();
        result["parse_errors"] = parse_errors_.load();
        result["completed_frames"] = completed_frames_.load();
        result["replaced_display_frames"] = replaced_display_frames_.load();
        result["latest_frame_points"] = latest_frame_points_.load();
        result["latest_frame_blocks"] = latest_frame_blocks_.load();
        result["sequence_gaps"] = sequence_gaps_.load();
        result["duplicate_packets"] = duplicate_packets_.load();
        result["out_of_order_packets"] = out_of_order_packets_.load();
        result["dropped_incomplete_frames"] = dropped_incomplete_frames_.load();
        result["receive_buffer_bytes"] = receive_buffer_bytes_;
        return result;
    }

private:
    static double unix_time_seconds() {
        const auto now = std::chrono::system_clock::now().time_since_epoch();
        return std::chrono::duration<double>(now).count();
    }

    void reset_session() {
        accumulator_.reset();
        has_last_sequence_ = false;
        last_sequence_ = 0;
        {
            std::lock_guard<std::mutex> lock(latest_mutex_);
            latest_points_.clear();
            latest_available_ = false;
        }
        received_packets_ = 0;
        parsed_packets_ = 0;
        parse_errors_ = 0;
        completed_frames_ = 0;
        replaced_display_frames_ = 0;
        latest_frame_points_ = 0;
        latest_frame_blocks_ = 0;
        sequence_gaps_ = 0;
        duplicate_packets_ = 0;
        out_of_order_packets_ = 0;
        dropped_incomplete_frames_ = 0;
    }

    void run() {
        std::array<std::uint8_t, 4096> buffer{};
        while (running_) {
            const ssize_t size = recv(
                socket_fd_,
                buffer.data(),
                buffer.size(),
                0
            );
            if (size < 0) {
                continue;
            }
            ++received_packets_;

            try {
                std::uint32_t sequence = 0;
                auto blocks = parse_packet_blocks(
                    buffer.data(),
                    static_cast<std::size_t>(size),
                    unix_time_seconds(),
                    &sequence
                );
                ++parsed_packets_;
                if (has_last_sequence_) {
                    const std::uint32_t delta = sequence - last_sequence_;
                    if (delta == 0) {
                        ++duplicate_packets_;
                        continue;
                    }
                    if (delta >= 0x80000000U) {
                        ++out_of_order_packets_;
                        continue;
                    }
                    if (delta > 1) {
                        sequence_gaps_ += static_cast<std::uint64_t>(delta - 1);
                        accumulator_.invalidate_current_frame();
                    }
                }
                has_last_sequence_ = true;
                last_sequence_ = sequence;
                auto completed = accumulator_.add_blocks(std::move(blocks));
                dropped_incomplete_frames_ = accumulator_.dropped_incomplete_frames();
                if (!completed) {
                    continue;
                }
                ++completed_frames_;
                latest_frame_points_ = completed->points.size();
                latest_frame_blocks_ = completed->blocks;
                std::lock_guard<std::mutex> lock(latest_mutex_);
                if (latest_available_) {
                    ++replaced_display_frames_;
                }
                latest_points_ = std::move(completed->points);
                latest_available_ = true;
            } catch (const std::exception &) {
                ++parse_errors_;
                accumulator_.invalidate_current_frame();
            }
        }
    }

    int port_;
    int socket_fd_ = -1;
    int receive_buffer_bytes_ = 0;
    std::atomic<bool> running_{false};
    std::thread receive_thread_;
    FrameAccumulator accumulator_;
    mutable std::mutex latest_mutex_;
    std::vector<PointXYZIT> latest_points_;
    bool latest_available_ = false;
    bool has_last_sequence_ = false;
    std::uint32_t last_sequence_ = 0;
    std::atomic<std::uint64_t> received_packets_{0};
    std::atomic<std::uint64_t> parsed_packets_{0};
    std::atomic<std::uint64_t> parse_errors_{0};
    std::atomic<std::uint64_t> completed_frames_{0};
    std::atomic<std::uint64_t> replaced_display_frames_{0};
    std::atomic<std::uint64_t> latest_frame_points_{0};
    std::atomic<std::uint64_t> latest_frame_blocks_{0};
    std::atomic<std::uint64_t> sequence_gaps_{0};
    std::atomic<std::uint64_t> duplicate_packets_{0};
    std::atomic<std::uint64_t> out_of_order_packets_{0};
    std::atomic<std::uint64_t> dropped_incomplete_frames_{0};
};

}  // namespace

PYBIND11_MODULE(_p128_native, module) {
    PYBIND11_NUMPY_DTYPE(
        PointXYZIT,
        x,
        y,
        z,
        intensity,
        timestamp,
        ring,
        distance,
        azimuth,
        elevation
    );
    module.def("parse_packet", &parse_packet, py::arg("payload"), py::arg("timestamp"));
    py::class_<FrameAssembler>(module, "FrameAssembler")
        .def(py::init<>())
        .def("add_packet", &FrameAssembler::add_packet, py::arg("payload"), py::arg("timestamp"))
        .def("stats", &FrameAssembler::stats);
    py::class_<Receiver>(module, "Receiver")
        .def(py::init<int>())
        .def("start", &Receiver::start)
        .def("stop", &Receiver::stop)
        .def("latest_frame", &Receiver::latest_frame)
        .def("stats", &Receiver::stats);
}
