#!/usr/bin/env python3
"""Compare both IDS models on one labeled sample and send one test event."""

import argparse
import subprocess
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from script.decision_tree.runtime.fluxo import FLOW_FEATURES

DEFAULT_DATASET = Path("datasets/dataset_final_tcc.csv")
DEFAULT_DECISION_TREE_MODEL = Path("script/decision_tree/model.joblib")
DEFAULT_LOGISTIC_MODEL = Path("script/regressao_logistica/model.joblib")


def carregar_modelo(model_path: Path, expected_algorithm: str) -> Any:
    if not model_path.is_file():
        raise FileNotFoundError(f"Modelo não encontrado: {model_path}")

    artifact = joblib.load(model_path)
    if not isinstance(artifact, dict) or "model" not in artifact:
        raise ValueError(f"O arquivo não contém um modelo válido: {model_path}")
    if artifact.get("algorithm") != expected_algorithm:
        raise ValueError(
            f"Esperado modelo '{expected_algorithm}', encontrado "
            f"'{artifact.get('algorithm')}'."
        )
    if artifact.get("features") != list(FLOW_FEATURES):
        raise ValueError(
            f"A ordem de features do modelo não corresponde ao runtime: {model_path}"
        )
    return artifact["model"]


def encontrar_amostra_com_alerta(
    dataset_path: Path,
    decision_tree: Any,
    logistic_regression: Any,
) -> tuple[int, int, int] | None:
    columns = list(pd.read_csv(dataset_path, nrows=0).columns)
    if "label" not in columns:
        raise ValueError("O dataset precisa conter a coluna 'label'.")

    feature_names = list(FLOW_FEATURES)
    missing = [name for name in feature_names if name not in columns]
    unexpected = [name for name in columns if name not in feature_names + ["label"]]
    if missing or unexpected:
        raise ValueError(
            "As colunas do dataset não correspondem ao formato do IDS. "
            f"Ausentes: {missing}; inesperadas: {unexpected}."
        )

    malicious_sample_index = 0
    with pd.read_csv(dataset_path, chunksize=4096) as chunks:
        for chunk in chunks:
            labels = pd.to_numeric(chunk["label"], errors="raise")
            if not labels.isin([0, 1]).all():
                raise ValueError("A coluna 'label' deve conter somente os valores 0 e 1.")

            malicious_rows = chunk.loc[labels == 1].dropna(subset=feature_names)
            if malicious_rows.empty:
                continue

            features = malicious_rows.loc[:, feature_names].apply(
                pd.to_numeric, errors="raise"
            )
            decision_predictions = decision_tree.predict(features)
            logistic_predictions = logistic_regression.predict(features)

            for decision_prediction, logistic_prediction in zip(
                decision_predictions, logistic_predictions
            ):
                malicious_sample_index += 1
                decision_label = int(decision_prediction)
                logistic_label = int(logistic_prediction)
                if decision_label == 1 or logistic_label == 1:
                    return (
                        malicious_sample_index,
                        decision_label,
                        logistic_label,
                    )

    return None


def enviar_notificacao(
    zabbix: str,
    host: str,
    item: str,
    message: str,
) -> None:
    command = [
        "zabbix_sender",
        "-z",
        zabbix,
        "-s",
        host,
        "-k",
        item,
        "-o",
        message,
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        check=False,
        text=True,
        timeout=5,
    )
    if result.stdout:
        print(result.stdout.strip())
    if result.stderr:
        print(result.stderr.strip())
    if result.returncode:
        raise RuntimeError(f"zabbix_sender terminou com código {result.returncode}.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Testa os dois modelos com a mesma amostra rotulada e envia "
            "uma notificação; não gera tráfego SSH."
        )
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument(
        "--modelo-arvore", type=Path, default=DEFAULT_DECISION_TREE_MODEL
    )
    parser.add_argument(
        "--modelo-logistico", type=Path, default=DEFAULT_LOGISTIC_MODEL
    )
    parser.add_argument("--zabbix", default="127.0.0.1")
    parser.add_argument("--zabbix-host", default="monitor")
    parser.add_argument("--zabbix-item", default="ids.ssh_bruteforce")
    args = parser.parse_args()

    if not args.dataset.is_file():
        raise FileNotFoundError(f"Dataset não encontrado: {args.dataset}")

    decision_tree = carregar_modelo(args.modelo_arvore, "Decision Tree")
    logistic_regression = carregar_modelo(
        args.modelo_logistico, "Regressão Logística"
    )
    result = encontrar_amostra_com_alerta(
        args.dataset,
        decision_tree,
        logistic_regression,
    )
    if result is None:
        print(
            "Nenhum dos modelos classificou amostras label=1 como maliciosas; "
            "nenhuma notificação foi enviada."
        )
        return

    sample_index, decision_label, logistic_label = result
    decision_result = "ALERTA" if decision_label == 1 else "sem alerta"
    logistic_result = "ALERTA" if logistic_label == 1 else "sem alerta"
    print(
        f"Amostra maliciosa #{sample_index}: Decision Tree={decision_result}; "
        f"Regressão Logística={logistic_result}."
    )
    print(
        "A amostra vem do CSV e pode ter sido usada no treinamento; "
        "o resultado não comprova generalização."
    )

    message = (
        "SIMULACAO IDS sem trafego SSH: amostra maliciosa; "
        f"Decision Tree={decision_result}; Regressao Logistica={logistic_result}."
    )
    enviar_notificacao(
        args.zabbix,
        args.zabbix_host,
        args.zabbix_item,
        message,
    )
    print("Uma notificação de teste foi enviada ao Zabbix.")


if __name__ == "__main__":
    main()
