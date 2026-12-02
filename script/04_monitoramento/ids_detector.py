#!/usr/bin/env python3
"""IDS em Tempo Real com Notificação no Zabbix.

Local de Execução: VM monitor (escutando na interface espelhada eth2).
Funcionamento:
1. Carrega o modelo Decision Tree treinado (.joblib).
2. Captura tráfego contínuo da interface espelhada via Scapy sniff.
3. Extrai features dos fluxos observados.
4. Faz a predição (0 = Benigno, 1 = Brute Force SSH).
5. Se detectar ataque, registra em log e dispara notificação via zabbix_sender.

Uso:
    sudo python3 script/04_monitoramento/ids_detector.py --interface eth2
"""

import argparse
import math
import os
import subprocess
import sys
import time
from typing import Dict, List, Tuple

try:
    import joblib
    import pandas as pd
    from scapy.all import sniff, IP, TCP
except ImportError:
    print("❌ Dependências ausentes. Instale com: pip3 install scapy pandas joblib")
    sys.exit(1)


def enviar_alerta_zabbix(zabbix_server: str, host_monitor: str, chave_item: str, mensagem: str) -> None:
    """Envia alerta via zabbix_sender para o Zabbix Server local."""
    cmd = [
        "zabbix_sender",
        "-z", zabbix_server,
        "-s", host_monitor,
        "-k", chave_item,
        "-o", mensagem,
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
    except Exception:
        pass


class IDSDetector:
    def __init__(self, model_path: str, zabbix_server: str = "127.0.0.1", zabbix_host: str = "monitor"):
        if not os.path.exists(model_path):
            print(f"❌ Erro: modelo treinado não encontrado em: {model_path}")
            print("Execute o treinamento primeiro: python3 script/03_treinamento/train_model.py")
            sys.exit(1)

        saved_data = joblib.load(model_path)
        self.model = saved_data["model"]
        self.features_order = saved_data["features"]
        self.zabbix_server = zabbix_server
        self.zabbix_host = zabbix_host
        self.active_flows: Dict[Tuple, Dict] = {}
        self.last_alert_time: Dict[str, float] = {}

    def classificar_fluxo(self, flow_data: Dict) -> int:
        dur = max(flow_data["last_time"] - flow_data["start_time"], 0.001)
        pkt_count = flow_data["packet_count"]
        total_bytes = flow_data["total_bytes"]
        avg_pkt_size = total_bytes / pkt_count if pkt_count > 0 else 0.0

        if len(flow_data["packet_sizes"]) > 1:
            var_size = sum((x - avg_pkt_size) ** 2 for x in flow_data["packet_sizes"]) / len(flow_data["packet_sizes"])
            std_pkt_size = math.sqrt(var_size)
        else:
            std_pkt_size = 0.0

        iats = flow_data["interarrival_times"]
        if iats:
            avg_iat = sum(iats) / len(iats)
            var_iat = sum((x - avg_iat) ** 2 for x in iats) / len(iats) if len(iats) > 1 else 0.0
            std_iat = math.sqrt(var_iat)
        else:
            avg_iat = 0.0
            std_iat = 0.0

        syn_c = flow_data["syn_count"]
        ack_c = flow_data["ack_count"]
        rst_c = flow_data["rst_count"]
        fin_c = flow_data["fin_count"]

        if syn_c > 0:
            if rst_c > 0:
                succ = max(0.0, 1.0 - (rst_c / (syn_c + rst_c)))
            else:
                succ = 1.0 if ack_c >= syn_c else 0.5
        else:
            succ = 0.0 if rst_c > 0 else 1.0

        features_dict = {
            "duration": dur,
            "total_packets": pkt_count,
            "total_bytes": total_bytes,
            "packet_rate": pkt_count / dur,
            "bytes_per_second": total_bytes / dur,
            "avg_packet_size": avg_pkt_size,
            "std_packet_size": std_pkt_size,
            "avg_interarrival_time": avg_iat,
            "std_interarrival_time": std_iat,
            "syn_count": syn_c,
            "ack_count": ack_c,
            "rst_count": rst_c,
            "fin_count": fin_c,
            "connection_success_rate": succ,
        }

        # Montar dataframe com mesma ordem do modelo
        df = pd.DataFrame([[features_dict.get(f, 0.0) for f in self.features_order]], columns=self.features_order)
        pred = self.model.predict(df)[0]
        return int(pred)

    def processar_pacote(self, pkt) -> None:
        if not pkt.haslayer(IP) or not pkt.haslayer(TCP):
            return

        # Foco na porta SSH (22)
        if pkt[TCP].dport != 22 and pkt[TCP].sport != 22:
            return

        src_ip = pkt[IP].src
        dst_ip = pkt[IP].dst
        sport = pkt[TCP].sport
        dport = pkt[TCP].dport
        pkt_time = float(pkt.time)
        pkt_len = len(pkt)
        flags = int(pkt[TCP].flags)

        key = (src_ip, sport, dst_ip, dport)

        if key not in self.active_flows:
            self.active_flows[key] = {
                "src": src_ip,
                "dst": dst_ip,
                "start_time": pkt_time,
                "last_time": pkt_time,
                "packet_count": 0,
                "total_bytes": 0,
                "packet_sizes": [],
                "interarrival_times": [],
                "syn_count": 0,
                "ack_count": 0,
                "rst_count": 0,
                "fin_count": 0,
            }

        f = self.active_flows[key]
        if f["packet_count"] > 0:
            f["interarrival_times"].append(pkt_time - f["last_time"])
        f["last_time"] = pkt_time
        f["packet_count"] += 1
        f["total_bytes"] += pkt_len
        f["packet_sizes"].append(pkt_len)

        if flags & 0x02:
            f["syn_count"] += 1
        if flags & 0x10:
            f["ack_count"] += 1
        if flags & 0x04:
            f["rst_count"] += 1
        if flags & 0x01:
            f["fin_count"] += 1

        # Avaliar quando a conexão fecha ou atinge volume típico de tentativa
        if flags & 0x04 or flags & 0x01 or f["packet_count"] >= 15:
            pred = self.classificar_fluxo(f)
            if pred == 1:
                origem = f["src"]
                agora = time.time()
                # Throttling de alerta: no máximo 1 alerta a cada 5s por IP atacante
                if agora - self.last_alert_time.get(origem, 0.0) > 5.0:
                    self.last_alert_time[origem] = agora
                    msg = f"🚨 ALERTA IDS: Ataque Brute Force SSH detectado! Origem: {origem} -> Destino: {f['dst']}:22"
                    print(f"[{time.strftime('%H:%M:%S')}] {msg}")
                    enviar_alerta_zabbix(self.zabbix_server, self.zabbix_host, "ids.ssh_bruteforce", msg)
            del self.active_flows[key]


def main() -> None:
    parser = argparse.ArgumentParser(description="IDS em tempo real para monitoramento de SSH Brute Force.")
    parser.add_argument("--interface", default="eth2", help="Interface de escuta espelhada (padrão: eth2).")
    parser.add_argument("--model", default="script/03_treinamento/ids_decision_tree.joblib", help="Modelo treinado.")
    parser.add_argument("--zabbix", default="127.0.0.1", help="Endereço do Zabbix Server.")
    args = parser.parse_args()

    print("==============================================================================")
    print(" [SISTEMA DE DETECÇÃO DE INTRUSÃO (IDS) - MONITORAMENTO ATIVO]")
    print(f" Interface de escuta : {args.interface}")
    print(f" Modelo carregado    : {args.model}")
    print(f" Servidor Zabbix     : {args.zabbix}")
    print("==============================================================================")
    print("Aguardando pacotes espelhados... Pressione Ctrl + C para encerrar.\n")

    detector = IDSDetector(args.model, args.zabbix)
    sniff(iface=args.interface, prn=detector.processar_pacote, store=False)


if __name__ == "__main__":
    main()

