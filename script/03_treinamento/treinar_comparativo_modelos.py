#!/usr/bin/env python3
"""Treinamento Comparativo de Modelos de ML para IDS - Com Métricas de Recursos.

Treina múltiplos algoritmos de classificação, exibe métricas no terminal,
salva relatório em CSV e gera gráficos comparativos incluindo consumo de
CPU e memória para você escolher manualmente qual modelo usar.

NÃO escolhe automaticamente o melhor modelo.
NÃO salva nenhum arquivo .joblib.

Uso:
    python3 script/03_treinamento/treinar_comparativo_modelos.py \
        --dataset datasets/2_horas/dataset_final_tcc.csv \
        --graficos documentos/resultados_comparativo

Modelos avaliados:
- Decision Tree (CART / Gini)
- Random Forest
- Regressão Logística
- Gaussian Naive Bayes
- K-Nearest Neighbors (KNN)
- XGBoost (se instalado)

Métricas avaliadas:
- Acurácia: proporção de classificações corretas
- Precisão: taxa de verdadeiros positivos entre os alertas
- Recall: capacidade de detectar todos os ataques reais
- F1-Score: média harmônica entre precisão e recall
- Matriz de confusão: distribuição de TP, TN, FP e FN
- Tempo de inferência: latência de classificação por fluxo
- CPU Treino (%): consumo de CPU durante o treinamento
- Memória Treino (MB): consumo de RAM durante o treinamento

Gráficos gerados (em documentos/resultados_comparativo/):
- comparativo_todos_modelos.png  -> barras agrupadas com todos os modelos
- matriz_confusao_todos.png      -> grade com matriz de confusão de todos
- metricas_<modelo>.png          -> gráfico individual por modelo
- relatorio_comparativo.csv      -> tabela completa para a monografia
"""

import argparse
import os
import sys
import time
from typing import Dict, List

import numpy as np
import pandas as pd

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns
    HAS_PLOT = True
except ImportError:
    HAS_PLOT = False

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
)

from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.linear_model import LogisticRegression

try:
    from xgboost import XGBClassifier
    HAS_XGB = True
except ImportError:
    HAS_XGB = False


if HAS_PLOT:
    plt.rcParams["figure.figsize"] = (12, 6)
    plt.rcParams["font.size"] = 10
    sns.set_style("whitegrid")


def listar_modelos_disponiveis() -> Dict[str, object]:
    """Retorna dicionário com todos os modelos a serem treinados."""
    modelos = {
        "Decision Tree": DecisionTreeClassifier(
            criterion="gini", max_depth=6, min_samples_split=5,
            min_samples_leaf=3, random_state=42
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=100, max_depth=10, random_state=42
        ),
        "Regressão Logística": make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=42)
        ),
        "Gaussian Naive Bayes": GaussianNB(),
        "KNN (k=5)": KNeighborsClassifier(n_neighbors=5),
    }

    if HAS_XGB:
        modelos["XGBoost"] = XGBClassifier(
            n_estimators=100, max_depth=6, learning_rate=0.1,
            random_state=42, eval_metric="logloss", verbosity=0
        )

    return modelos


def medir_recursos() -> tuple:
    """Retorna (memória MB, CPU %) do processo atual."""
    if HAS_PSUTIL:
        processo = psutil.Process(os.getpid())
        memoria_mb = processo.memory_info().rss / (1024 * 1024)
        cpu_pct = processo.cpu_percent(interval=0.1)
        return memoria_mb, cpu_pct
    return 0.0, 0.0


def avaliar_modelo(
    nome: str,
    clf,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
) -> Dict:
    """Treina um classificador e retorna dicionário com métricas e recursos."""

    # Recursos antes do treino
    mem_antes, cpu_antes = medir_recursos()

    start_train = time.time()
    clf.fit(X_train, y_train)
    tempo_treino_ms = (time.time() - start_train) * 1000

    # Recursos após o treino
    mem_depois, cpu_depois = medir_recursos()
    memoria_treino_mb = round(mem_depois - mem_antes, 2) if mem_depois > mem_antes else 0.0
    cpu_treino_pct = round(cpu_depois - cpu_antes, 2) if cpu_depois > cpu_antes else 0.0

    start_infer = time.time()
    y_pred = clf.predict(X_test)
    tempo_infer_total_ms = (time.time() - start_infer) * 1000
    tempo_por_fluxo_ms = tempo_infer_total_ms / len(X_test)

    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    cm = confusion_matrix(y_test, y_pred)

    if cm.size == 4:
        tn, fp, fn, tp = cm.ravel()
    else:
        tn = fp = fn = tp = 0

    return {
        "Modelo": nome,
        "Acurácia": round(acc, 4),
        "Precisão": round(prec, 4),
        "Recall": round(rec, 4),
        "F1-Score": round(f1, 4),
        "Treino (ms)": round(tempo_treino_ms, 2),
        "Inferência (ms/fluxo)": round(tempo_por_fluxo_ms, 4),
        "CPU Treino (%)": cpu_treino_pct,
        "Memória Treino (MB)": memoria_treino_mb,
        "TP": int(tp),
        "TN": int(tn),
        "FP": int(fp),
        "FN": int(fn),
        "cm": cm,
        "model": clf,
    }


def plotar_comparativo_todos(resultados: List[Dict], pasta_saida: str) -> None:
    """Gera um gráfico com barras agrupadas comparando todos os modelos."""
    if not HAS_PLOT:
        return

    df = pd.DataFrame([
        {k: v for k, v in r.items()
         if k in ["Modelo", "Acurácia", "Precisão", "Recall", "F1-Score",
                  "Inferência (ms/fluxo)", "CPU Treino (%)", "Memória Treino (MB)"]}
        for r in resultados
    ])

    metricas_pct = ["Acurácia", "Precisão", "Recall", "F1-Score"]
    metricas_brutas = ["Inferência (ms/fluxo)", "CPU Treino (%)", "Memória Treino (MB)"]
    modelos = df["Modelo"].tolist()

    fig, axes = plt.subplots(2, 1, figsize=(16, 10))
    fig.suptitle("Comparativo de Métricas e Recursos - Todos os Modelos de ML",
                 fontsize=14, fontweight="bold")

    # --- Gráfico 1: Métricas de classificação (%) ---
    ax1 = axes[0]
    x = np.arange(len(modelos))
    largura = 0.2
    cores_pct = sns.color_palette("Set2", len(metricas_pct))

    for i, metrica in enumerate(metricas_pct):
        valores = (df[metrica] * 100).tolist()
        offset = (i - len(metricas_pct) / 2) * largura + largura / 2
        ax1.bar(x + offset, valores, largura, label=metrica, color=cores_pct[i])

    ax1.set_ylabel("Valor (%)")
    ax1.set_title("Métricas de Classificação (%)", fontsize=12)
    ax1.set_xticks(x)
    ax1.set_xticklabels(modelos, rotation=15, ha="right")
    ax1.set_ylim(0, 105)
    ax1.legend(loc="upper right", ncol=2, fontsize=9)
    ax1.axhline(y=85, color="red", linestyle="--", linewidth=1, alpha=0.7,
                label="Mínimo TCC (85%)")

    # --- Gráfico 2: Recursos e Inferência ---
    ax2 = axes[1]
    cores_brutas = sns.color_palette("Set1", len(metricas_brutas))

    for i, metrica in enumerate(metricas_brutas):
        valores = df[metrica].tolist()
        offset = (i - len(metricas_brutas) / 2) * largura + largura / 2
        ax2.bar(x + offset, valores, largura, label=metrica, color=cores_brutas[i])

    ax2.set_ylabel("Valor")
    ax2.set_title("Inferência (ms/fluxo), CPU Treino (%) e Memória Treino (MB)", fontsize=12)
    ax2.set_xticks(x)
    ax2.set_xticklabels(modelos, rotation=15, ha="right")
    ax2.legend(loc="upper right", ncol=3, fontsize=9)
    ax2.axhline(y=50, color="red", linestyle="--", linewidth=1, alpha=0.7,
                label="Limite TCC Inferência (50ms)")

    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    caminho = os.path.join(pasta_saida, "comparativo_todos_modelos.png")
    plt.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"📊 Gráfico comparativo salvo: {caminho}")


def plotar_matriz_confusao_todos(resultados: List[Dict], pasta_saida: str) -> None:
    """Gera uma grade com matriz de confusão de todos os modelos."""
    if not HAS_PLOT:
        return

    n = len(resultados)
    cols = 3
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(5 * cols, 4 * rows))
    if n == 1:
        axes = [axes]
    axes = np.array(axes).flatten()

    for idx, res in enumerate(resultados):
        ax = axes[idx]
        cm = res["cm"]
        sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", ax=ax,
                    cbar=False, annot_kws={"size": 12})
        ax.set_title(f"{res['Modelo']}\nTP={res['TP']} TN={res['TN']} FP={res['FP']} FN={res['FN']}",
                     fontsize=10)
        ax.set_xlabel("Predito")
        ax.set_ylabel("Real")

    for j in range(n, len(axes)):
        fig.delaxes(axes[j])

    plt.tight_layout()
    caminho = os.path.join(pasta_saida, "matriz_confusao_todos.png")
    plt.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"📊 Matrizes de confusão (todas) salvas: {caminho}")


def plotar_metricas_individual(resultados: List[Dict], pasta_saida: str) -> None:
    """Gera um gráfico de barras separado para cada modelo."""
    if not HAS_PLOT:
        return

    metricas = ["Acurácia", "Precisão", "Recall", "F1-Score"]
    cores = sns.color_palette("Set2", len(metricas))

    for res in resultados:
        nome = res["Modelo"]
        valores = [res[m] * 100 for m in metricas]

        fig, ax = plt.subplots(figsize=(8, 5))
        barras = ax.bar(metricas, valores, color=cores, edgecolor="black", linewidth=0.5)

        ax.set_ylabel("Valor (%)")
        ax.set_ylim(0, 105)
        ax.set_title(f"Métricas do Modelo: {nome}", fontsize=12, fontweight="bold")
        ax.set_xticklabels(metricas, rotation=15)

        for barra, v in zip(barras, valores):
            ax.text(barra.get_x() + barra.get_width() / 2, barra.get_height() + 1,
                    f"{v:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold")

        ax.axhline(y=85, color="red", linestyle="--", linewidth=1, alpha=0.7,
                   label="Mínimo TCC (85%)")
        ax.legend(loc="lower right", fontsize=9)

        plt.tight_layout()
        nome_arquivo = f"metricas_{nome.lower().replace(' ', '_').replace('(', '').replace(')', '')}.png"
        caminho = os.path.join(pasta_saida, nome_arquivo)
        plt.savefig(caminho, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"📊 Gráfico individual salvo: {caminho}")


def plotar_recursos_individual(resultados: List[Dict], pasta_saida: str) -> None:
    """Gera um gráfico separado para cada modelo com CPU, Memória e Inferência."""
    if not HAS_PLOT:
        return

    metricas = ["Inferência (ms/fluxo)", "CPU Treino (%)", "Memória Treino (MB)"]
    cores = sns.color_palette("Set1", len(metricas))

    for res in resultados:
        nome = res["Modelo"]
        valores = [res[m] for m in metricas]

        fig, ax = plt.subplots(figsize=(8, 5))
        barras = ax.bar(metricas, valores, color=cores, edgecolor="black", linewidth=0.5)

        ax.set_ylabel("Valor")
        ax.set_title(f"Recursos e Inferência: {nome}", fontsize=12, fontweight="bold")
        ax.set_xticklabels(metricas, rotation=15)

        for barra, v in zip(barras, valores):
            ax.text(barra.get_x() + barra.get_width() / 2, barra.get_height() + max(valores) * 0.02,
                    f"{v:.2f}", ha="center", va="bottom", fontsize=10, fontweight="bold")

        plt.tight_layout()
        nome_arquivo = f"recursos_{nome.lower().replace(' ', '_').replace('(', '').replace(')', '')}.png"
        caminho = os.path.join(pasta_saida, nome_arquivo)
        plt.savefig(caminho, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"📊 Gráfico de recursos salvo: {caminho}")


def salvar_relatorio_csv(resultados: List[Dict], caminho: str) -> None:
    """Salva relatório comparativo em CSV."""
    colunas = [
        "Modelo", "Acurácia", "Precisão", "Recall", "F1-Score",
        "Treino (ms)", "Inferência (ms/fluxo)", "CPU Treino (%)", "Memória Treino (MB)",
        "TP", "TN", "FP", "FN"
    ]
    df = pd.DataFrame([
        {k: v for k, v in r.items() if k in colunas}
        for r in resultados
    ])
    df = df.sort_values("F1-Score", ascending=False)
    df.to_csv(caminho, index=False, encoding="utf-8")
    print(f"📄 Relatório CSV salvo: {caminho}")


def treinar_comparativo(
    dataset_path: str,
    pasta_graficos: str,
    test_size: float = 0.20,
    random_state: int = 42,
) -> None:
    """Fluxo principal: treina modelos, exibe métricas e gera gráficos."""

    print("=" * 80)
    print(" [TREINAMENTO COMPARATIVO DE MODELOS DE ML - IDS]")
    print("=" * 80)

    if not HAS_PSUTIL:
        print("⚠️  psutil não instalado. CPU e Memória não serão medidos.")
        print("   Instale com: pip3 install psutil\n")

    if not os.path.exists(dataset_path):
        print(f"❌ Erro: dataset não encontrado: {dataset_path}")
        sys.exit(1)

    os.makedirs(pasta_graficos, exist_ok=True)

    print(f"\n📂 Carregando dataset: {dataset_path}")
    df = pd.read_csv(dataset_path).dropna()
    if "label" not in df.columns:
        print("❌ Erro: coluna 'label' não encontrada no dataset!")
        sys.exit(1)

    df["label"] = df["label"].astype(int)
    X = df.drop(columns=["label"])
    y = df["label"]

    distribuicao = y.value_counts().to_dict()
    print(f"   Total de registros : {len(df)}")
    print(f"   Features           : {list(X.columns)}")
    print(f"   Distribuição       : Benignos (0) = {distribuicao.get(0, 0)} | "
          f"Brute Force (1) = {distribuicao.get(1, 0)}")

    if len(distribuicao) < 2:
        print("❌ Erro: o dataset precisa conter ambas as classes (0 e 1)!")
        sys.exit(1)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    print(f"\n   Treino : {len(X_train)} amostras")
    print(f"   Teste  : {len(X_test)} amostras\n")

    modelos = listar_modelos_disponiveis()
    print(f"🤖 Modelos a serem treinados: {', '.join(modelos.keys())}\n")

    resultados = []
    for nome, clf in modelos.items():
        print(f"   ▶ Treinando {nome} ...")
        try:
            res = avaliar_modelo(nome, clf, X_train, y_train, X_test, y_test)
            resultados.append(res)
            print(f"      ✅ Acurácia: {res['Acurácia']*100:.2f}% | "
                  f"Precisão: {res['Precisão']*100:.2f}% | "
                  f"Recall: {res['Recall']*100:.2f}% | "
                  f"F1: {res['F1-Score']*100:.2f}% | "
                  f"Inf: {res['Inferência (ms/fluxo)']} ms/fluxo | "
                  f"CPU: {res['CPU Treino (%)']}% | "
                  f"RAM: {res['Memória Treino (MB)']} MB | "
                  f"TP={res['TP']} TN={res['TN']} FP={res['FP']} FN={res['FN']}")
        except Exception as e:
            print(f"      ⚠️  {nome} falhou: {e}")
            print(f"      ⏩ Pulando {nome}...")

    if not resultados:
        print("❌ Nenhum modelo foi treinado com sucesso.")
        sys.exit(1)

    # Relatório CSV
    caminho_csv = os.path.join(pasta_graficos, "relatorio_comparativo.csv")
    salvar_relatorio_csv(resultados, caminho_csv)

    # Tabela final no terminal
    print("\n" + "=" * 120)
    print(" [TABELA COMPARATIVA FINAL]")
    print("=" * 120)
    tabela = pd.DataFrame([
        {k: v for k, v in r.items()
         if k in ["Modelo", "Acurácia", "Precisão", "Recall", "F1-Score",
                  "Inferência (ms/fluxo)", "CPU Treino (%)", "Memória Treino (MB)",
                  "TP", "TN", "FP", "FN"]}
        for r in resultados
    ])
    tabela = tabela.sort_values("F1-Score", ascending=False)
    print(tabela.to_string(index=False))
    print("=" * 120)

    # Gráficos
    if HAS_PLOT:
        print("\n🎨 Gerando gráficos comparativos...")
        plotar_comparativo_todos(resultados, pasta_graficos)
        plotar_matriz_confusao_todos(resultados, pasta_graficos)
        plotar_metricas_individual(resultados, pasta_graficos)
        plotar_recursos_individual(resultados, pasta_graficos)
        print("✅ Todos os gráficos foram gerados.")
    else:
        print("\n⚠️ matplotlib/seaborn não instalados. Gráficos não gerados.")

    print("\nℹ️  Nenhum modelo foi selecionado automaticamente.")
    print("   Use a tabela acima e os gráficos para escolher manualmente o melhor.")
    print("\n✅ Treinamento comparativo concluído!")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Treina e compara modelos de ML com métricas de recursos."
    )
    parser.add_argument(
        "--dataset",
        default="datasets/dataset_final_tcc.csv",
        help="Caminho do CSV rotulado (padrão: datasets/dataset_final_tcc.csv)",
    )
    parser.add_argument(
        "--graficos",
        default="documentos/resultados_comparativo",
        help="Pasta para salvar gráficos e relatório CSV (padrão: documentos/resultados_comparativo)",
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.20,
        help="Proporção de teste (padrão: 0.20)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Seed aleatória para reprodutibilidade (padrão: 42)",
    )

    args = parser.parse_args()

    treinar_comparativo(
        dataset_path=args.dataset,
        pasta_graficos=args.graficos,
        test_size=args.test_size,
        random_state=args.seed,
    )


if __name__ == "__main__":
    main()