"""Shared SSH flow keying and feature calculations for the live IDS."""

import math
from dataclasses import dataclass, field

FlowKey = tuple[str, int, str, int, str]
FLOW_FEATURES = (
    "duration",
    "total_packets",
    "total_bytes",
    "packet_rate",
    "bytes_per_second",
    "avg_packet_size",
    "std_packet_size",
    "avg_interarrival_time",
    "std_interarrival_time",
    "syn_count",
    "ack_count",
    "rst_count",
    "fin_count",
    "connection_success_rate",
)


def make_flow_key(src_ip: str, src_port: int, dst_ip: str, dst_port: int) -> FlowKey:
    """Return a bidirectional TCP flow key, matching the offline extractor."""
    source = (src_ip, src_port)
    destination = (dst_ip, dst_port)
    first, second = sorted((source, destination))
    return (first[0], first[1], second[0], second[1], "TCP")


@dataclass
class FlowState:
    client_ip: str
    server_ip: str
    start_time: float
    last_time: float
    packet_count: int = 0
    total_bytes: int = 0
    packet_sizes: list[int] = field(default_factory=list)
    interarrival_times: list[float] = field(default_factory=list)
    syn_count: int = 0
    ack_count: int = 0
    rst_count: int = 0
    fin_count: int = 0
    generation: int = 0

    @property
    def closed(self) -> bool:
        return self.rst_count > 0 or self.fin_count >= 2

    def add_packet(self, packet_time: float, packet_length: int, tcp_flags: int) -> None:
        if self.packet_count:
            interval = packet_time - self.last_time
            if interval >= 0:
                self.interarrival_times.append(interval)

        self.last_time = packet_time
        self.packet_count += 1
        self.total_bytes += packet_length
        self.packet_sizes.append(packet_length)
        self.generation += 1

        if tcp_flags & 0x02:
            self.syn_count += 1
        if tcp_flags & 0x10:
            self.ack_count += 1
        if tcp_flags & 0x04:
            self.rst_count += 1
        if tcp_flags & 0x01:
            self.fin_count += 1

    def to_features(self) -> dict[str, float | int]:
        duration = self.last_time - self.start_time
        if duration <= 0:
            duration = 0.001

        average_packet_size = (
            round(self.total_bytes / self.packet_count, 4)
            if self.packet_count
            else 0.0
        )
        if len(self.packet_sizes) > 1:
            variance = sum(
                (size - average_packet_size) ** 2 for size in self.packet_sizes
            ) / len(self.packet_sizes)
            std_packet_size = round(math.sqrt(variance), 4)
        else:
            std_packet_size = 0.0

        if self.interarrival_times:
            average_interval = sum(self.interarrival_times) / len(
                self.interarrival_times
            )
            if len(self.interarrival_times) > 1:
                interval_variance = sum(
                    (interval - average_interval) ** 2
                    for interval in self.interarrival_times
                ) / len(self.interarrival_times)
                std_interarrival_time = round(math.sqrt(interval_variance), 6)
            else:
                std_interarrival_time = 0.0
            average_interarrival_time = round(average_interval, 6)
        else:
            average_interarrival_time = 0.0
            std_interarrival_time = 0.0

        if self.syn_count:
            if self.rst_count:
                success_rate = max(
                    0.0,
                    round(
                        1.0 - self.rst_count / (self.syn_count + self.rst_count),
                        4,
                    ),
                )
            else:
                success_rate = 1.0 if self.ack_count >= self.syn_count else 0.5
        else:
            success_rate = 0.0 if self.rst_count else 1.0

        return {
            "duration": round(duration, 4),
            "total_packets": self.packet_count,
            "total_bytes": self.total_bytes,
            "packet_rate": round(self.packet_count / duration, 4),
            "bytes_per_second": round(self.total_bytes / duration, 4),
            "avg_packet_size": average_packet_size,
            "std_packet_size": std_packet_size,
            "avg_interarrival_time": average_interarrival_time,
            "std_interarrival_time": std_interarrival_time,
            "syn_count": self.syn_count,
            "ack_count": self.ack_count,
            "rst_count": self.rst_count,
            "fin_count": self.fin_count,
            "connection_success_rate": success_rate,
        }
