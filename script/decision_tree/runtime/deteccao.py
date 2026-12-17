"""Shared packet capture, flow processing, prediction, and alert runtime."""

import argparse
import heapq
import logging
import subprocess
import time
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from scapy.all import IP, TCP, sniff

from .fluxo import FLOW_FEATURES, FlowKey, FlowState, make_flow_key

LOGGER = logging.getLogger(__name__)
IDLE_TIMEOUT_SECONDS = 30.0


class IDSRuntime:
    def __init__(
        self,
        model_path: Path,
        zabbix_server: str = "127.0.0.1",
        zabbix_host: str = "monitor",
        zabbix_item: str = "ids.ssh_bruteforce",
        alert_interval: float = 5.0,
    ) -> None:
        if not model_path.is_file():
            raise FileNotFoundError(f"Modelo não encontrado: {model_path}")

        artifact = joblib.load(model_path)
        if not isinstance(artifact, dict):
            raise ValueError("O arquivo do modelo não tem o formato esperado.")
        if "model" not in artifact or "features" not in artifact:
            raise ValueError("O artefato precisa conter 'model' e 'features'.")
        if not isinstance(artifact["features"], list) or not all(
            isinstance(name, str) for name in artifact["features"]
        ):
            raise ValueError("A lista de features do artefato é inválida.")
        if artifact["features"] != list(FLOW_FEATURES):
            raise ValueError("A ordem de features do modelo não corresponde ao runtime.")

        self.model = artifact["model"]
        self.features_order: list[str] = artifact["features"]
        self.zabbix_server = zabbix_server
        self.zabbix_host = zabbix_host
        self.zabbix_item = zabbix_item
        self.alert_interval = alert_interval
        self.active_flows: dict[FlowKey, FlowState] = {}
        self.expiry_heap: list[tuple[float, int, FlowKey]] = []
        self.last_alert_time: dict[str, float] = {}

    def _expire_flows(self, packet_time: float) -> None:
        while (
            self.expiry_heap
            and packet_time - self.expiry_heap[0][0] > IDLE_TIMEOUT_SECONDS
        ):
            last_time, generation, key = heapq.heappop(self.expiry_heap)
            flow = self.active_flows.get(key)
            if flow is None or flow.generation != generation:
                continue
            if flow.last_time != last_time:
                continue

            del self.active_flows[key]
            self._classify_flow(flow)

    def process_packet(self, packet: Any) -> None:
        packet_time = float(packet.time)
        self._expire_flows(packet_time)

        if not packet.haslayer(IP) or not packet.haslayer(TCP):
            return

        tcp = packet[TCP]
        if tcp.dport != 22 and tcp.sport != 22:
            return

        src_ip = packet[IP].src
        dst_ip = packet[IP].dst
        src_port = int(tcp.sport)
        dst_port = int(tcp.dport)
        key = make_flow_key(src_ip, src_port, dst_ip, dst_port)

        flow = self.active_flows.get(key)
        if flow is None:
            client_ip, server_ip = (
                (src_ip, dst_ip) if dst_port == 22 else (dst_ip, src_ip)
            )
            flow = FlowState(
                client_ip=client_ip,
                server_ip=server_ip,
                start_time=packet_time,
                last_time=packet_time,
            )
            self.active_flows[key] = flow

        flow.add_packet(packet_time, len(packet), int(tcp.flags))
        heapq.heappush(self.expiry_heap, (flow.last_time, flow.generation, key))

        if flow.closed:
            del self.active_flows[key]
            self._classify_flow(flow)

    def _classify_flow(self, flow: FlowState) -> None:
        values = flow.to_features()
        missing = [name for name in self.features_order if name not in values]
        if missing:
            raise ValueError(f"Features ausentes para a predição: {missing}")

        features = pd.DataFrame(
            [[values[name] for name in self.features_order]],
            columns=self.features_order,
        )
        prediction = int(self.model.predict(features)[0])
        if prediction != 1:
            return

        now = time.time()
        if now - self.last_alert_time.get(flow.client_ip, 0.0) < self.alert_interval:
            return

        self.last_alert_time[flow.client_ip] = now
        message = (
            "ALERTA IDS: Brute Force SSH detectado! "
            f"Origem: {flow.client_ip} -> Destino: {flow.server_ip}:22"
        )
        LOGGER.warning(message)
        self._send_alert(message)

    def _send_alert(self, message: str) -> None:
        command = [
            "zabbix_sender",
            "-z",
            self.zabbix_server,
            "-s",
            self.zabbix_host,
            "-k",
            self.zabbix_item,
            "-o",
            message,
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                check=False,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.SubprocessError) as error:
            LOGGER.error("Não foi possível enviar alerta ao Zabbix: %s", error)
            return

        if result.returncode:
            LOGGER.error(
                "zabbix_sender retornou %s: %s",
                result.returncode,
                result.stderr.strip() or result.stdout.strip(),
            )

    def flush_all(self) -> None:
        for flow in self.active_flows.values():
            self._classify_flow(flow)
        self.active_flows.clear()
        self.expiry_heap.clear()

    def run(self, interface: str) -> None:
        LOGGER.info("IDS iniciado na interface %s; aguardando pacotes SSH.", interface)
        try:
            sniff(iface=interface, prn=self.process_packet, store=False)
        except KeyboardInterrupt:
            LOGGER.info("Interrupção recebida; finalizando fluxos ativos.")
        finally:
            self.flush_all()


def run_detector(default_model: Path, description: str) -> None:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--interface", default="eth2", help="Interface de captura.")
    parser.add_argument("--model", type=Path, default=default_model, help="Modelo .joblib.")
    parser.add_argument("--zabbix", default="127.0.0.1", help="Endereço do Zabbix Server.")
    parser.add_argument("--zabbix-host", default="monitor", help="Host configurado no Zabbix.")
    parser.add_argument(
        "--zabbix-item",
        default="ids.ssh_bruteforce",
        help="Chave do item trapper no Zabbix.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    runtime = IDSRuntime(
        model_path=args.model,
        zabbix_server=args.zabbix,
        zabbix_host=args.zabbix_host,
        zabbix_item=args.zabbix_item,
    )
    runtime.run(args.interface)
