#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>

#include <array>
#include <chrono>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>

int main(int argc, char** argv) {
    if (argc < 2 || argc > 4) {
        std::fprintf(stderr, "Usage: %s DESTINATION_IP [LISTEN_PORT] [DESTINATION_PORT]\n", argv[0]);
        return 2;
    }

    const int listenPort = argc >= 3 ? std::atoi(argv[2]) : 7505;
    const int destinationPort = argc >= 4 ? std::atoi(argv[3]) : listenPort;
    const int receiver = socket(AF_INET, SOCK_DGRAM, 0);
    const int sender = socket(AF_INET, SOCK_DGRAM, 0);
    if (receiver < 0 || sender < 0) {
        std::perror("socket");
        return 1;
    }

    const int receiveBufferSize = 16 * 1024 * 1024;
    const int sendBufferSize = 16 * 1024 * 1024;
    setsockopt(receiver, SOL_SOCKET, SO_RCVBUF, &receiveBufferSize, sizeof(receiveBufferSize));
    setsockopt(sender, SOL_SOCKET, SO_SNDBUF, &sendBufferSize, sizeof(sendBufferSize));

    sockaddr_in local{};
    local.sin_family = AF_INET;
    local.sin_addr.s_addr = htonl(INADDR_ANY);
    local.sin_port = htons(static_cast<uint16_t>(listenPort));
    if (bind(receiver, reinterpret_cast<sockaddr*>(&local), sizeof(local)) < 0) {
        std::perror("bind");
        return 1;
    }

    sockaddr_in destination{};
    destination.sin_family = AF_INET;
    destination.sin_port = htons(static_cast<uint16_t>(destinationPort));
    if (inet_pton(AF_INET, argv[1], &destination.sin_addr) != 1) {
        std::fprintf(stderr, "Invalid destination IP: %s\n", argv[1]);
        return 2;
    }

    std::fprintf(stderr, "Forwarding UDP 0.0.0.0:%d -> %s:%d\n", listenPort, argv[1], destinationPort);
    std::array<unsigned char, 65536> packet{};
    uint64_t packets = 0;
    uint64_t bytes = 0;
    uint64_t dropped = 0;
    auto reportTime = std::chrono::steady_clock::now();

    while (true) {
        const ssize_t received = recv(receiver, packet.data(), packet.size(), 0);
        if (received < 0) {
            if (errno == EINTR) continue;
            std::perror("recv");
            return 1;
        }
        const ssize_t sent = sendto(
            sender,
            packet.data(),
            static_cast<size_t>(received),
            0,
            reinterpret_cast<sockaddr*>(&destination),
            sizeof(destination)
        );
        if (sent < 0 && (errno == ENOBUFS || errno == EAGAIN)) {
            ++dropped;
        } else if (sent != received) {
            std::perror("sendto");
            return 1;
        } else {
            ++packets;
            bytes += static_cast<uint64_t>(received);
        }

        const auto now = std::chrono::steady_clock::now();
        const double elapsed = std::chrono::duration<double>(now - reportTime).count();
        if (elapsed >= 1.0) {
            std::fprintf(stderr, "packets=%llu dropped=%llu rate=%.1f Mbit/s\n",
                static_cast<unsigned long long>(packets),
                static_cast<unsigned long long>(dropped),
                static_cast<double>(bytes) * 8.0 / elapsed / 1'000'000.0);
            packets = 0;
            bytes = 0;
            dropped = 0;
            reportTime = now;
        }
    }
}
