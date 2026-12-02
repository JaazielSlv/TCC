#!/usr/bin/env python3
"""Comparativo de Modelos: Avaliação de Desempenho por Tempo de Simulação (1h vs 2h vs 5h).

Gera a tabela comparativa acadêmica demonstrando o impacto do volume de dados
e tempo de exposição na qualidade da detecção do IDS.

Uso:
    python3 script/03_treinamento/evaluate_models.py \
        --ds1h datasets/dataset_1h.csv \
        --ds2h datasets/dataset_2h.csv \
        --ds5h datasets/dataset_5h.csv
"""

import argparse
import os
import sys
import pandas as pd
from sklearn.tree import DecisionTreeClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix
import time


def avaliar_dataset(nome: str, caminho: str):
    if not os.path.exists(caminho):
        return None

    df = pd.read_csv(caminho).dropna()
    if "label" not in df.columns:
        return None

    df["label"] = df["label"].astype(int)
    X = df.drop(columns=["label"])
    y = df["label"]

    if len(y.unique()) < 2:
        return None

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    clf = DecisionTreeClassifier(max_depth=6, random_state=42)
    start_train = time.time()
    clf.fit(X_train, y_train)
    train_time = (time.time() - start_train) * 1000

    start_infer = time.time()
    y_pred = clf.predict(X_test)
    infer_time_per_flow = ((time.time() - start_infer) * 1000) / len(X_test)

    cm = confusion_matrix(y_test, y_pred)
    fp = cm[0][1] if len(cm) > 1 else 0
    tn = cm[0][0] if len(cm) > 1 else 1
    fp_rate = (fp / (fp + tn)) * 100 if (fp + tn) > 0 else 0.0

    return {
        "Cenário": nome,
        "Total Fluxos": len(df),
        "Acurácia (%)": round(accuracy_score(y_test, y_pred) * 100, 2),
        "Precisão (%)": round(precision_score(y_test, y_pred, zero_division=0) * 100, 2),
        "Recall (%)": round(recall_score(y_test, y_pred, zero_division=0) * 100, 2),
        "F1-Score (%)": round(f1_score(y_test, y_pred, zero_division=0) * 100, 2),
        "Taxa Falsos Positivos (%)": round(fp_rate, 2),
        "Inferência (ms/fluxo)": round(infer_time_per_flow, 4),
    }


def main():
    parser = argparse.ArgumentParser(description="Compara métricas dos datasets de 1h, 2h e 5h.")
    parser.add_argument("--ds1h", default="datasets/dataset_1h.csv", help="Dataset da simulação de 1 hora.")
    parser.add_argument("--ds2h", default="datasets/dataset_2h.csv", help="Dataset da simulação de 2 horas.")
    parser.add_argument("--ds5h", default="datasets/dataset_5h.csv", help="Dataset da simulação de 5 horas.")
    args = parser.parse_args()

    cenarios = [
        ("Simulação 1 Hora", args.ds1h),
        ("Simulação 2 Horas", args.ds2h),
        ("Simulação 5 Horas", args.ds5h),
    ]

    resultados = []
    for nome, path in cenarios:
        res = avaliar_dataset(nome, path)
        if res:
            resultados.append(res)

    if not resultados:
        print("⚠️ Nenhum dos datasets comparativos foi encontrado para gerar a tabela.")
        print("Gere os datasets de 1h, 2h e 5h primeiro através do pipeline!")
        return

    res_df = pd.DataFrame(resultados)
    print("\n" + "=" * 90)
    print(" [TABELA COMPARATIVA DE DESEMPENHO DO TCC: 1H vs 2H vs 5H]")
    print("=" * 90)
    print(res_df.to_string(index=False))
    print("=" * 90)


if __name__ == "__main__":
    main()

