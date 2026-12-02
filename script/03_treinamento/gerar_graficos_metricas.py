#!/usr/bin/env python3
"""
================================================================================
 GERAÇÃO DE GRÁFICOS A PARTIR DO CSV DE MÉTRICAS
================================================================================

Este script lê o CSV gerado pelo gerar_metricas_modelos.py e cria:

1. Um gráfico individual para cada modelo com: Acurácia, Precisão, Recall,
   F1-Score, CPU IDS, Memória IDS e Tempo de Inferência
2. Um gráfico final comparando todos os modelos lado a lado
3. Uma grade com matrizes de confusão de todos os modelos

Os gráficos são salvos na mesma pasta do CSV.

Uso:
    python3 script/03_treinamento/gerar_graficos_metricas.py \
        --csv documentos/resultados_comparativo/relatorio_modelos_ids.csv \
        --saida documentos/resultados_comparativo

================================================================================
"""

import argparse
import os
import sys
from typing import List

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


def carregar_csv(caminho: str) -> pd.DataFrame:
    """Carrega o CSV de métricas."""
    if not os.path.exists(caminho):
        print(f"❌ Erro: CSV não encontrado: {caminho}")
        sys.exit(1)
    df = pd.read_csv(caminho)
    if df.empty:
        print("❌ Erro: CSV vazio!")
        sys.exit(1)
    return df


def nome_arquivo_seguro(nome: str) -> str:
    """Converte nome do modelo em nome de arquivo seguro."""
    return nome.lower().replace(" ", "_").replace("(", "").replace(")", "")


def gerar_grafico_individual(
    modelo: str,
    linha: pd.Series,
    pasta_saida: str,
) -> None:
    """Gera gráfico individual de um modelo com todas as métricas."""
    if not HAS_PLOT:
        return

    metricas_classificacao = ["Acurácia", "Precisão", "Recall", "F1-Score"]
    metricas_recursos = ["CPU IDS (%)", "Memória IDS (MB)", "Inferência (ms/fluxo)"]
    cores_class = sns.color_palette("Set2", len(metricas_classificacao))
    cores_rec = sns.color_palette("Set1", len(metricas_recursos))

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle(f"Modelo: {modelo}", fontsize=14, fontweight="bold")

    # --- Gráfico 1: Métricas de classificação (%) ---
    ax1 = axes[0]
    valores_class = [linha[m] * 100 for m in metricas_classificacao]
    barras1 = ax1.bar(metricas_classificacao, valores_class,
                      color=cores_class, edgecolor="black", linewidth=0.5)
    ax1.set_ylabel("Valor (%)")
    ax1.set_ylim(0, 105)
    ax1.set_title("Qualidade de Detecção")
    ax1.set_xticklabels(metricas_classificacao, rotation=15)

    for barra, v in zip(barras1, valores_class):
        ax1.text(barra.get_x() + barra.get_width() / 2, v + 1,
                 f"{v:.1f}%", ha="center", va="bottom",
                 fontsize=10, fontweight="bold")

    # --- Gráfico 2: Recursos e Inferência ---
    ax2 = axes[1]
    valores_rec = [linha[m] for m in metricas_recursos]
    barras2 = ax2.bar(metricas_recursos, valores_rec,
                      color=cores_rec, edgecolor="black", linewidth=0.5)
    ax2.set_ylabel("Valor")
    ax2.set_title("Recursos e Inferência")
    ax2.set_xticklabels(metricas_recursos, rotation=15)

    max_v = max(valores_rec) if max(valores_rec) > 0 else 1
    for barra, v in zip(barras2, valores_rec):
        ax2.text(barra.get_x() + barra.get_width() / 2, v + max_v * 0.02,
                 f"{v:.2f}", ha="center", va="bottom",
                 fontsize=10, fontweight="bold")

    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    nome_arq = f"metricas_{nome_arquivo_seguro(modelo)}.png"
    caminho = os.path.join(pasta_saida, nome_arq)
    plt.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"📊 Gráfico individual: {caminho}")


def gerar_grafico_comparativo_todos(df: pd.DataFrame, pasta_saida: str) -> None:
    """Gera gráfico final comparando todos os modelos."""
    if not HAS_PLOT:
        return

    modelos = df["Modelo"].tolist()

    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle("Comparativo Final - Todos os Modelos de ML para IDS",
                 fontsize=14, fontweight="bold")

    # --- 1. Qualidade de detecção (%) ---
    ax1 = axes[0, 0]
    metricas_class = ["Acurácia", "Precisão", "Recall", "F1-Score"]
    cores = sns.color_palette("Set2", len(metricas_class))
    x = np.arange(len(modelos))
    largura = 0.2

    for i, m in enumerate(metricas_class):
        valores = (df[m] * 100).tolist()
        offset = (i - len(metricas_class) / 2) * largura + largura / 2
        ax1.bar(x + offset, valores, largura, label=m, color=cores[i])

    ax1.set_ylabel("Valor (%)")
    ax1.set_title("Qualidade de Detecção (%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(modelos, rotation=15)
    ax1.set_ylim(0, 105)
    ax1.legend(fontsize=8, ncol=2)

    # --- 2. CPU IDS (%) ---
    ax2 = axes[0, 1]
    valores_cpu = df["CPU IDS (%)"].tolist()
    ax2.bar(modelos, valores_cpu,
            color=sns.color_palette("Reds", len(modelos)),
            edgecolor="black", linewidth=0.5)
    ax2.set_ylabel("CPU (%)")
    ax2.set_title("Consumo de CPU como IDS")
    ax2.tick_params(axis="x", rotation=15)

    max_cpu = max(valores_cpu) if max(valores_cpu) > 0 else 1
    for i, v in enumerate(valores_cpu):
        ax2.text(i, v + max_cpu * 0.02, f"{v:.1f}%",
                 ha="center", va="bottom", fontsize=8)

    # --- 3. Memória IDS (MB) ---
    ax3 = axes[1, 0]
    valores_mem = df["Memória IDS (MB)"].tolist()
    ax3.bar(modelos, valores_mem,
            color=sns.color_palette("Blues", len(modelos)),
            edgecolor="black", linewidth=0.5)
    ax3.set_ylabel("Memória (MB)")
    ax3.set_title("Consumo de Memória como IDS")
    ax3.tick_params(axis="x", rotation=15)

    max_mem = max(valores_mem) if max(valores_mem) > 0 else 1
    for i, v in enumerate(valores_mem):
        ax3.text(i, v + max_mem * 0.02, f"{v:.1f}",
                 ha="center", va="bottom", fontsize=8)

    # --- 4. Inferência (ms/fluxo) ---
    ax4 = axes[1, 1]
    valores_inf = df["Inferência (ms/fluxo)"].tolist()
    ax4.bar(modelos, valores_inf,
            color=sns.color_palette("Greens", len(modelos)),
            edgecolor="black", linewidth=0.5)
    ax4.set_ylabel("ms por fluxo")
    ax4.set_title("Tempo de Inferência por Fluxo")
    ax4.tick_params(axis="x", rotation=15)

    max_inf = max(valores_inf) if max(valores_inf) > 0 else 0.001
    for i, v in enumerate(valores_inf):
        ax4.text(i, v + max_inf * 0.02, f"{v:.4f}",
                 ha="center", va="bottom", fontsize=8)

    max_inf = max(valores_inf) if max(valores_inf) > 0 else 0.001
    for i, v in enumerate(valores_inf):
        ax4.text(i, v + max_inf * 0.02, f"{v:.4f}",
                 ha="center", va="bottom", fontsize=8)

    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    caminho = os.path.join(pasta_saida, "comparativo_todos_modelos.png")
    plt.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"📊 Gráfico comparativo final: {caminho}")


def gerar_matrizes_confusao(df: pd.DataFrame, pasta_saida: str) -> None:
    """Gera grade com matrizes de confusão de todos os modelos."""
    if not HAS_PLOT:
        return

    n = len(df)
    cols = 3
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(5 * cols, 4 * rows))
    if n == 1:
        axes = [axes]
    axes = np.array(axes).flatten()

    for idx, linha in df.iterrows():
        ax = axes[idx]
        modelo = linha["Modelo"]
        tp, tn, fp, fn = int(linha["TP"]), int(linha["TN"]), int(linha["FP"]), int(linha["FN"])
        cm = np.array([[tn, fp], [fn, tp]])

        sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", ax=ax,
                    cbar=False, annot_kws={"size": 12})
        ax.set_title(f"{modelo}\nTP={tp} TN={tn} FP={fp} FN={fn}",
                     fontsize=10)
        ax.set_xlabel("Predito")
        ax.set_ylabel("Real")

    for j in range(n, len(axes)):
        fig.delaxes(axes[j])

    plt.tight_layout()
    caminho = os.path.join(pasta_saida, "matriz_confusao_todos.png")
    plt.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"📊 Matrizes de confusão: {caminho}")


def executar(caminho_csv: str, pasta_saida: str) -> None:
    """Fluxo principal: lê CSV e gera gráficos."""

    print("=" * 80)
    print(" [GERAÇÃO DE GRÁFICOS A PARTIR DO CSV DE MÉTRICAS]")
    print("=" * 80)

    if not HAS_PLOT:
        print("❌ matplotlib/seaborn não instalados.")
        print("   Instale com: pip3 install matplotlib seaborn")
        sys.exit(1)

    df = carregar_csv(caminho_csv)
    os.makedirs(pasta_saida, exist_ok=True)

    print(f"\n📂 CSV carregado: {caminho_csv}")
    print(f"   Modelos encontrados: {', '.join(df['Modelo'].tolist())}\n")

    # Gerar gráfico individual para cada modelo
    for _, linha in df.iterrows():
        gerar_grafico_individual(linha["Modelo"], linha, pasta_saida)

    # Gerar gráfico comparativo de todos
    gerar_grafico_comparativo_todos(df, pasta_saida)

    # Gerar matrizes de confusão
    gerar_matrizes_confusao(df, pasta_saida)

    print("\n" + "=" * 80)
    print(" [TODOS OS GRÁFICOS FORAM GERADOS]")
    print("=" * 80)
    print(f"\n📁 Pasta de saída: {pasta_saida}/")
    print("\nArquivos gerados:")
    for arquivo in sorted(os.listdir(pasta_saida)):
        print(f"   - {arquivo}")
    print("\n✅ Concluído!")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gera gráficos a partir do CSV de métricas dos modelos."
    )
    parser.add_argument(
        "--csv",
        default="documentos/resultados_comparativo/relatorio_modelos_ids.csv",
        help="Caminho do CSV de métricas",
    )
    parser.add_argument(
        "--saida",
        default="documentos/resultados_comparativo",
        help="Pasta para salvar os gráficos",
    )

    args = parser.parse_args()
    executar(args.csv, args.saida)


if __name__ == "__main__":
    main()