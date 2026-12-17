import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import joblib
import pandas as pd
from scapy.all import ICMP, IP, TCP
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from script.regressao_logistica.runtime.deteccao import IDSRuntime
from script.regressao_logistica.runtime.fluxo import FlowState, make_flow_key
from script.regressao_logistica.runtime.treinamento import train_and_save
from script.simular_notificacao import (
    encontrar_amostra_com_alerta,
    enviar_notificacao,
)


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
]


class AlwaysBenign:
    def predict(self, features):
        return [0 for _ in range(len(features))]


class AlwaysAttack:
    def predict(self, features):
        return [1 for _ in range(len(features))]


class FlowFeatureTests(unittest.TestCase):
    def test_flow_key_is_bidirectional(self):
        forward = make_flow_key("192.168.56.11", 40000, "192.168.57.20", 22)
        reverse = make_flow_key("192.168.57.20", 22, "192.168.56.11", 40000)

        self.assertEqual(forward, reverse)

    def test_features_match_offline_extractor_formulas(self):
        flow = FlowState(
            client_ip="192.168.56.11",
            server_ip="192.168.57.20",
            start_time=1.0,
            last_time=1.0,
        )
        flow.add_packet(1.0, 60, 0x02)
        flow.add_packet(1.1, 100, 0x10)
        flow.add_packet(1.2, 80, 0x10)

        features = flow.to_features()

        self.assertEqual(features["duration"], 0.2)
        self.assertEqual(features["total_packets"], 3)
        self.assertEqual(features["total_bytes"], 240)
        self.assertEqual(features["syn_count"], 1)
        self.assertEqual(features["ack_count"], 2)
        self.assertEqual(features["connection_success_rate"], 1.0)


class RuntimeFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        model_path = Path(self.temp_dir.name) / "model.joblib"
        joblib.dump(
            {"model": AlwaysBenign(), "features": FEATURES},
            model_path,
        )
        self.runtime = IDSRuntime(model_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_opposite_directions_are_aggregated_and_idle_flow_expires(self):
        syn = IP(src="192.168.56.11", dst="192.168.57.20") / TCP(
            sport=40000, dport=22, flags="S"
        )
        syn.time = 1.0
        syn_ack = IP(src="192.168.57.20", dst="192.168.56.11") / TCP(
            sport=22, dport=40000, flags="SA"
        )
        syn_ack.time = 1.1

        self.runtime.process_packet(syn)
        self.runtime.process_packet(syn_ack)

        self.assertEqual(len(self.runtime.active_flows), 1)
        flow = next(iter(self.runtime.active_flows.values()))
        self.assertEqual(flow.packet_count, 2)
        self.assertEqual(flow.client_ip, "192.168.56.11")
        self.assertEqual(flow.server_ip, "192.168.57.20")

        unrelated_packet = IP(src="192.168.56.11", dst="192.168.57.20") / ICMP()
        unrelated_packet.time = 32.0
        self.runtime.process_packet(unrelated_packet)

        self.assertEqual(self.runtime.active_flows, {})

    def test_reset_closes_flow(self):
        reset = IP(src="192.168.56.11", dst="192.168.57.20") / TCP(
            sport=40001, dport=22, flags="R"
        )
        reset.time = 1.0

        self.runtime.process_packet(reset)

        self.assertEqual(self.runtime.active_flows, {})

    def test_attack_alert_is_sent_and_throttled_per_source(self):
        self.runtime.model = AlwaysAttack()
        with patch.object(self.runtime, "_send_alert") as send_alert:
            for source_port, packet_time in ((40002, 1.0), (40003, 2.0)):
                reset = IP(src="192.168.56.11", dst="192.168.57.20") / TCP(
                    sport=source_port, dport=22, flags="R"
                )
                reset.time = packet_time
                self.runtime.process_packet(reset)

        send_alert.assert_called_once()
        self.assertIn("192.168.56.11", send_alert.call_args.args[0])


class ModelTrainingTests(unittest.TestCase):
    def test_model_artifact_trains_and_preserves_feature_order(self):
        values = [0.0, 0.1, 0.2, 0.8, 0.9, 1.0]
        dataset = pd.DataFrame(
            {name: values for name in FEATURES}
        )
        dataset["label"] = [0, 0, 0, 1, 1, 1]
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=42),
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            dataset_path = root / "dataset.csv"
            dataset.to_csv(dataset_path, index=False)
            model_path = root / "model.joblib"
            train_and_save(
                dataset_path, model_path, "Regressão Logística", model
            )
            artifact = joblib.load(model_path)

            self.assertEqual(artifact["algorithm"], "Regressão Logística")
            self.assertEqual(artifact["features"], FEATURES)
            self.assertEqual(
                len(artifact["model"].predict(dataset[FEATURES])),
                len(dataset),
            )


class NotificationSimulationTests(unittest.TestCase):
    def test_both_models_are_checked_on_the_same_malicious_sample(self):
        dataset = pd.DataFrame(
            {name: [0.5] for name in FEATURES}
        )
        dataset["label"] = [1]

        with tempfile.TemporaryDirectory() as temporary_directory:
            dataset_path = Path(temporary_directory) / "dataset.csv"
            dataset.to_csv(dataset_path, index=False)

            self.assertEqual(
                encontrar_amostra_com_alerta(
                    dataset_path, AlwaysAttack(), AlwaysBenign()
                ),
                (1, 1, 0),
            )
            self.assertEqual(
                encontrar_amostra_com_alerta(
                    dataset_path, AlwaysAttack(), AlwaysAttack()
                ),
                (1, 1, 1),
            )

    def test_notification_uses_configured_zabbix_trapper(self):
        response = SimpleNamespace(returncode=0, stdout="", stderr="")
        with patch(
            "script.simular_notificacao.subprocess.run",
            return_value=response,
        ) as sender:
            enviar_notificacao(
                "127.0.0.1",
                "monitor",
                "ids.ssh_bruteforce",
                "SIMULACAO IDS",
            )

        command = sender.call_args.args[0]
        self.assertEqual(command[0], "zabbix_sender")
        self.assertEqual(command[command.index("-s") + 1], "monitor")
        self.assertEqual(command[command.index("-k") + 1], "ids.ssh_bruteforce")


if __name__ == "__main__":
    unittest.main()
