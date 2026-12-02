#!/usr/bin/env python3
"""Treinamento e Avaliação Comparativa de Modelos de Machine Learning (IDS).

Algoritmos avaliados:
1. Decision Tree (Modelo principal para produção/borda)
2. Random Forest (Ensemble para comparar robustez)
3. Gaussian Naive Bayes (Baseline probabilístico ultraleve)
4. K-Nearest Neighbors - KNN (Benchmark geométrico/baseado em instâncias)

Métricas geradas:
- Acurácia Global, Precisão, Recall, F1-Score
- Matriz de Confusão e Taxa de Falsos Positivos
- Tempo de Treinamento (ms) e Tempo Médio de Inferência (ms/fluxo)
- Exportação do modelo Decision Tree (.joblib)

Uso:
    python3 script/03_treinamento/train_model.py --dataset datasets/dataset_final_tcc.csv
"""

import argparse
import os
import sys
import time

try:
    import joblib
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
    from sklearn.model_selection import train_test_split
    from sklearn.naive_bayes import GaussianNB
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.tree import DecisionTreeClassifier
except ImportError:
    print("❌ Dependências ausentes. Instale com: pip3 install pandas scikit-learn joblib")
    sys.exit(1)


def avaliar_classificador(nome: str, clf, X_train, y_train, X_test, y_test):
    start_train = time.time()
    clf.fit(X_train, y_train)
    tempo_treino_ms = (time.time() - start_train) * 1000

    start_infer = time.time()
    y_pred = clf.predict(X_test)
    tempo_infer_total_ms = (time.time() - start_infer) * 1000
    tempo_por_fluxo_ms = tempo_infer_total_ms / len(X_test)

    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    cm = confusion_matrix(y_test, y_pred)

    fp = cm[0][1] if len(cm) > 1 else 0
    tn = cm[0][0] if len(cm) > 1 else 1
    fp_rate = (fp / (fp + tn)) * 100 if (fp + tn) > 0 else 0.0

    return {
        "Algoritmo": nome,
        "Acurácia (%)": round(acc * 100, 2),
        "Precisão (%)": round(prec * 100, 2),
        "Recall (%)": round(rec * 100, 2),
        "F1-Score (%)": round(f1 * 100, 2),
        "Falsos Positivos (%)": round(fp_rate, 2),
        "Treino (ms)": round(tempo_treino_ms, 2),
        "Inferência (ms/fluxo)": round(tempo_por_fluxo_ms, 4),
        "cm": cm,
        "y_pred": y_pred,
        "model": clf,
    }


def treinar(dataset_path: str, max_depth: int = 6, output_model: str = "script/03_treinamento/ids_decision_tree.joblib") -> None:
    if not os.path.exists(dataset_path):
        print(f"❌ Erro: dataset não encontrado: {dataset_path}")
        sys.exit(1)

    print("==============================================================================")
    print(" [TREINAMENTO E BENCHMARK DE MODELOS DE MACHINE LEARNING]")
    print(f" Dataset de entrada : {dataset_path}")
    print("==============================================================================")

    df = pd.read_csv(dataset_path).dropna()
    if "label" not in df.columns:
        print("❌ Erro: coluna 'label' não encontrada no dataset!")
        sys.exit(1)

    df["label"] = df["label"].astype(int)
    X = df.drop(columns=["label"])
    y = df["label"]

    distribuicao = y.value_counts().to_dict()
    print(f"Total de registros : {len(df)}")
    print(f"Distribuição       : Benignos (0) = {distribuicao.get(0, 0)} | Brute Force (1) = {distribuicao.get(1, 0)}")

    if len(distribuicao) < 2:
        print("❌ Erro: o dataset precisa conter ambas as classes (0 e 1) para treinamento!")
        sys.exit(1)

    # Divisão estratificada (80% treino, 20% teste)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    print(f"Conjunto de Treino : {len(X_train)} amostras")
    print(f"Conjunto de Teste  : {len(X_test)} amostras\n")

    # Lista dos 4 modelos avaliados
    modelos = [
        ("Decision Tree (CART)", DecisionTreeClassifier(criterion="gini", max_depth=max_depth, min_samples_split=5, min_samples_leaf=3, random_state=42)),
        ("Random Forest", RandomForestClassifier(n_estimators=50, max_depth=max_depth, random_state=42)),
        ("Gaussian Naive Bayes", GaussianNB()),
        ("K-Nearest Neighbors (KNN)", KNeighborsClassifier(n_neighbors=5)),
    ]

    resultados_comparativos = []
    dt_result = None

    for nome, clf in modelos:
        print(f"Treinando e avaliando {nome}...")
        res = avaliar_classificador(nome, clf, X_train, y_train, X_test, y_test)
        resultados_comparativos.append(res)
        if "Decision Tree" in nome:
            dt_result = res

    # Tabela comparativa
    tabela_df = pd.DataFrame([
        {k: v for k, v in r.items() if k not in ["cm", "y_pred", "model"]}
        for r in resultados_comparativos
    ])

    print("\n" + "=" * 95)
    print(" [TABELA COMPARATIVA DE MODELOS DE ML - BENCHMARK DO TCC]")
    print("=" * 95)
    print(tabela_df.to_string(index=False))
    print("=" * 95)

    # Detalhes específicos da Decision Tree (modelo em produção)
    cm = dt_result["cm"]
    clf_dt = dt_result["model"]

    print("\n--- MATRIZ DE CONFUSÃO: DECISION TREE (PRODUÇÃO) ---")
    print(f"                  Predito 0 (Benigno)  Predito 1 (Brute Force)")
    print(f"Real 0 (Benigno)        {cm[0][0]:<20} {cm[0][1]}")
    if len(cm) > 1:
        print(f"Real 1 (Brute Force)    {cm[1][0]:<20} {cm[1][1]}")

    print("\n--- IMPORTÂNCIA DAS CARACTERÍSTICAS (DECISION TREE) ---")
    importancias = sorted(zip(X.columns, clf_dt.feature_importances_), key=lambda x: x[1], reverse=True)
    for feat, imp in importancias:
        if imp > 0.001:
            barra = "█" * int(imp * 30)
            print(f"  {feat:<25}: {imp * 100:6.2f}% {barra}")

    # Salvar modelo principal
    os.makedirs(os.path.dirname(output_model) or ".", exist_ok=True)
    joblib.dump({"model": clf_dt, "features": list(X.columns)}, output_model)
    print(f"\n✅ Modelo Decision Tree serializado com sucesso em: {output_model}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Treina e compara modelos de ML para detecção de Brute Force.")
    parser.add_argument("--dataset", required=True, help="Caminho do CSV rotulado.")
    parser.add_argument("--depth", type=int, default=6, help="Profundidade máxima da árvore (padrão: 6).")
    parser.add_argument("--output", default="script/03_treinamento/ids_decision_tree.joblib", help="Arquivo de saída do modelo.")
    args = parser.parse_args()

    treinar(args.dataset, args.depth, args.output)


if __name__ == "__main__":
    main()
