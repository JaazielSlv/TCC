#!/usr/bin/env python3
"""Extrai features comportamentais de fluxo de um arquivo PCAP usando streaming.

Otimizado para grandes capturas (1h, 2h, 5h) sem estourar a memória RAM da VM.
Utiliza PcapReader da Scapy e expiração de fluxos por inatividade (idle timeout)
ou encerramento de conexão (FIN/RST).

Features selecionadas especificamente para identificação de Brute Force SSH:
- duration
- total_packets
- total_bytes
- packet_rate
- bytes_per_second
- avg_packet_size
- std_packet_size
- avg_interarrival_time
- std_interarrival_time
- syn_count
- ack_count
- rst_count
- fin_count
- connection_success_rate
- label (0 = benigno, 1 = brute_force)
"""

import argparse
import csv
import math
import os
import sys
import time
from typing import Dict, List, Optional, Tuple

try:
    from scapy.all import PcapReader, IP, TCP, UDP, ICMP
except ImportError:
    print("Erro: scapy não instalado. Execute: pip3 install scapy")
    sys.exit(1)

FEATURES = [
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
    "label",
]


class FlowTracker:
    def __init__(self, key: Tuple):
        self.key = key
        self.start_time: float = 0.0
        self.last_time: float = 0.0
        self.packet_count: int = 0
        self.total_bytes: int = 0
        self.packet_sizes: List[int] = []
        self.interarrival_times: List[float] = []
        self.syn_count: int = 0
        self.ack_count: int = 0
        self.rst_count: int = 0
        self.fin_count: int = 0
        self.closed: bool = False

    def add_packet(self, pkt_time: float, pkt_len: int, tcp_flags: Optional[int] = None) -> None:
        if self.packet_count == 0:
            self.start_time = pkt_time
            self.last_time = pkt_time
        else:
            delta = float(pkt_time - self.last_time)
            if delta >= 0:
                self.interarrival_times.append(delta)
            self.last_time = pkt_time

        self.packet_count += 1
        self.total_bytes += pkt_len
        self.packet_sizes.append(pkt_len)

        if tcp_flags is not None:
            if tcp_flags & 0x02:  # SYN
                self.syn_count += 1
            if tcp_flags & 0x10:  # ACK
                self.ack_count += 1
            if tcp_flags & 0x04:  # RST
                self.rst_count += 1
                self.closed = True
            if tcp_flags & 0x01:  # FIN
                self.fin_count += 1
                if self.fin_count >= 2:
                    self.closed = True

    def to_features(self, default_label: str = "") -> Dict:
        duration = float(self.last_time - self.start_time)
        if duration <= 0:
            duration = 0.001  # Evita divisão por zero

        packet_rate = round(self.packet_count / duration, 4)
        bytes_per_second = round(self.total_bytes / duration, 4)
        avg_packet_size = round(self.total_bytes / self.packet_count, 4) if self.packet_count > 0 else 0.0

        # Desvio padrão do tamanho dos pacotes
        if len(self.packet_sizes) > 1:
            mean_size = avg_packet_size
            variance = sum((x - mean_size) ** 2 for x in self.packet_sizes) / len(self.packet_sizes)
            std_packet_size = round(math.sqrt(variance), 4)
        else:
            std_packet_size = 0.0

        # Média e desvio padrão do tempo entre pacotes
        if self.interarrival_times:
            avg_interarrival = sum(self.interarrival_times) / len(self.interarrival_times)
            if len(self.interarrival_times) > 1:
                variance_iat = sum((x - avg_interarrival) ** 2 for x in self.interarrival_times) / len(self.interarrival_times)
                std_interarrival = math.sqrt(variance_iat)
            else:
                std_interarrival = 0.0
            avg_interarrival_time = round(avg_interarrival, 6)
            std_interarrival_time = round(std_interarrival, 6)
        else:
            avg_interarrival_time = 0.0
            std_interarrival_time = 0.0

        # connection_success_rate ajustada para escala [0.0, 1.0]:
        # Penaliza conexões abortadas por RST e valoriza conclusões limpas com SYN/ACK sem RST
        if self.syn_count > 0:
            if self.rst_count > 0:
                success_rate = max(0.0, round(1.0 - (self.rst_count / (self.syn_count + self.rst_count)), 4))
            else:
                success_rate = 1.0 if self.ack_count >= self.syn_count else 0.5
        else:
            success_rate = 0.0 if self.rst_count > 0 else 1.0

        return {
            "duration": round(duration, 4),
            "total_packets": self.packet_count,
            "total_bytes": self.total_bytes,
            "packet_rate": packet_rate,
            "bytes_per_second": bytes_per_second,
            "avg_packet_size": avg_packet_size,
            "std_packet_size": std_packet_size,
            "avg_interarrival_time": avg_interarrival_time,
            "std_interarrival_time": std_interarrival_time,
            "syn_count": self.syn_count,
            "ack_count": self.ack_count,
            "rst_count": self.rst_count,
            "fin_count": self.fin_count,
            "connection_success_rate": success_rate,
            "label": default_label,
        }


def processar_pcap(pcap_path: str, output_path: str, label: str = "", idle_timeout: float = 30.0) -> int:
    """Processa arquivo PCAP via streaming gerando CSV de features."""
    if not os.path.exists(pcap_path):
        print(f"❌ Erro: arquivo PCAP não encontrado: {pcap_path}")
        sys.exit(1)

    print(f"Iniciando extração de features em: {pcap_path}")
    print(f"Arquivo CSV de saída: {output_path}")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    active_flows: Dict[Tuple, FlowTracker] = {}
    total_packets_read = 0
    total_flows_written = 0

    with open(output_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(FEATURES)

        with PcapReader(pcap_path) as pcap_reader:
            for pkt in pcap_reader:
                total_packets_read += 1

                if not pkt.haslayer(IP):
                    continue

                src_ip = pkt[IP].src
                dst_ip = pkt[IP].dst
                pkt_len = len(pkt)
                pkt_time = float(pkt.time)
                tcp_flags = None

                if pkt.haslayer(TCP):
                    src_port = pkt[TCP].sport
                    dst_port = pkt[TCP].dport
                    proto = "TCP"
                    tcp_flags = int(pkt[TCP].flags)
                elif pkt.haslayer(UDP):
                    src_port = pkt[UDP].sport
                    dst_port = pkt[UDP].dport
                    proto = "UDP"
                elif pkt.haslayer(ICMP):
                    src_port = 0
                    dst_port = 0
                    proto = "ICMP"
                else:
                    continue

                # Pareamento bidirecional consistente do fluxo
                if (src_ip, src_port) <= (dst_ip, dst_port):
                    flow_key = (src_ip, src_port, dst_ip, dst_port, proto)
                else:
                    flow_key = (dst_ip, dst_port, src_ip, src_port, proto)

                # Verifica se o fluxo ativo já expirou por inatividade
                if flow_key in active_flows:
                    tracker = active_flows[flow_key]
                    if (pkt_time - tracker.last_time) > idle_timeout or tracker.closed:
                        # Flush do fluxo anterior expirado
                        features = tracker.to_features(label)
                        writer.writerow([features[f] for f in FEATURES])
                        total_flows_written += 1
                        del active_flows[flow_key]

                if flow_key not in active_flows:
                    active_flows[flow_key] = FlowTracker(flow_key)

                active_flows[flow_key].add_packet(pkt_time, pkt_len, tcp_flags)

                if total_packets_read % 25000 == 0:
                    print(f"   Processados {total_packets_read} pacotes ({total_flows_written} fluxos exportados)...")

        # Flush dos fluxos restantes na memória
        for tracker in active_flows.values():
            features = tracker.to_features(label)
            writer.writerow([features[f] for f in FEATURES])
            total_flows_written += 1

    print(f"✅ Extração finalizada com sucesso!")
    print(f"   Total de pacotes lidos : {total_packets_read}")
    print(f"   Total de fluxos gerados: {total_flows_written}")
    print(f"   CSV salvo em           : {output_path}")
    return total_flows_written


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrai features de tráfego para detecção de SSH Brute Force.")
    parser.add_argument("--pcap", required=True, help="Caminho do arquivo PCAP de entrada.")
    parser.add_argument("--output", default=None, help="Caminho do CSV de saída.")
    parser.add_argument("--label", default="", help="Rótulo a aplicar nos fluxos (0=benigno, 1=bruteforce).")
    parser.add_argument("--timeout", type=float, default=30.0, help="Idle timeout em segundos para segmentar fluxos (padrão: 30s).")
    args = parser.parse_args()

    if args.output is None:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        base = os.path.basename(args.pcap).replace(".pcap", "")
        suffix = f"_label_{args.label}" if args.label != "" else ""
        args.output = f"datasets/{base}_features_{timestamp}{suffix}.csv"

    processar_pcap(args.pcap, args.output, args.label, args.timeout)


if __name__ == "__main__":
    main()

