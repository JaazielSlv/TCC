#!/usr/bin/env python3
"""
================================================================================
 GERAÇÃO DE MÉTRICAS DOS MODELOS DE ML PARA IDS
================================================================================

Este script:
1. Treina vários modelos de Machine Learning
2. Simula cada modelo rodando como IDS (inferência em tempo real)
3. Mede CPU, memória e tempo de inferência durante essa simulação
4. Salva TUDO em um arquivo CSV para uso posterior na geração de gráficos

NÃO gera gráficos aqui. Apenas o CSV.

Uso:
    python3 script/03_treinamento/gerar_metricas_modelos.py \
        --dataset datasets/2_horas/dataset_final_tcc.csv \
        --saida documentos/resultados_comparativo/relatorio_modelos_ids.csv \
        --duracao-ids 8

Métricas salvas no CSV:
- Acurácia: proporção de classificações corretas
- Precisão: taxa de verdadeiros positivos entre os alertas gerados
- Recall: capacidade de detectar todos os ataques reais
- F1-Score: média harmônica entre precisão e recall
- Matriz de confusão: TP, TN, FP, FN
- Tempo de inferência: latência de classificação por fluxo (ms)
- CPU IDS (%): consumo de CPU durante a execução como IDS
- Memória IDS (MB): consumo de memória durante a execução como IDS

================================================================================
"""

import argparse
import os
import sys
import time
from typing import Dict, List

import numpy as np
import pandas as pd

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


def listar_modelos() -> Dict[str, object]:
    """Lista todos os modelos que serão comparados."""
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
        "Naive Bayes": GaussianNB(),
        "KNN (k=5)": KNeighborsClassifier(n_neighbors=5),
    }

    if HAS_XGB:
        modelos["XGBoost"] = XGBClassifier(
            n_estimators=100, max_depth=6, learning_rate=0.1,
            random_state=42, eval_metric="logloss", verbosity=0
        )

    return modelos


def inicializar_medicao_cpu() -> None:
    """Inicializa a medição de CPU (chamada única antes do loop)."""
    if HAS_PSUTIL:
        psutil.cpu_percent(interval=None)


def amostrar_cpu() -> float:
    """Retorna o uso instantâneo de CPU do sistema em % (não bloqueante)."""
    if HAS_PSUTIL:
        return psutil.cpu_percent(interval=None)
    return 0.0


def medir_memoria_processo() -> float:
    """Retorna a memória RSS do processo atual em MB."""
    if HAS_PSUTIL:
        processo = psutil.Process(os.getpid())
        return processo.memory_info().rss / (1024 * 1024)
    return 0.0


def simular_como_ids(
    nome: str,
    clf,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    duracao_segundos: int = 8,
) -> Dict:
    """
    Simula o modelo rodando como IDS por um período de tempo.
    Faz inferências contínuas em loop e amostra a CPU do sistema a cada iteração.
    """
    X_array = X_test.values
    n_amostras = len(X_array)
    
    amostras_cpu = []
    memoria_pico_mb = 0.0
    
    # Inicializa medição de CPU (primeira chamada retorna 0, serve só de referência)
    inicializar_medicao_cpu()
    
    start_total = time.time()
    amostras_processadas = 0
    
    # Loop de inferência contínua (simula o IDS rodando em tempo real)
    while (time.time() - start_total) < duracao_segundos:
        # Faz inferência em lote
        lote_tamanho = min(1000, n_amostras)
        indices = np.random.choice(n_amostras, size=lote_tamanho, replace=True)
        lote = X_array[indices]
        
        clf.predict(lote)
        amostras_processadas += lote_tamanho
        
        # Amostra CPU instantânea após cada lote de inferência
        cpu_atual = amostrar_cpu()
        amostras_cpu.append(cpu_atual)
        
        # Amostra memória
        mem_atual = medir_memoria_processo()
        if mem_atual > memoria_pico_mb:
            memoria_pico_mb = mem_atual
    
    tempo_total_s = time.time() - start_total
    
    # Métricas de classificação no conjunto de teste completo
    y_pred = clf.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    cm = confusion_matrix(y_test, y_pred)
    
    if cm.size == 4:
        tn, fp, fn, tp = cm.ravel()
    else:
        tn = fp = fn = tp = 0
    
    # CPU média: descarta a primeira amostra (que é 0 por causa da inicialização)
    amostras_validas = amostras_cpu[1:] if len(amostras_cpu) > 1 else amostras_cpu
    cpu_media = round(np.mean(amostras_validas), 2) if amostras_validas else 0.0
    
    memoria_pico = round(memoria_pico_mb, 2)
    inferencia_ms = round((tempo_total_s * 1000) / amostras_processadas, 4) if amostras_processadas > 0 else 0.0
    
    return {
        "Modelo": nome,
        "Acurácia": round(acc, 4),
        "Precisão": round(prec, 4),
        "Recall": round(rec, 4),
        "F1-Score": round(f1, 4),
        "CPU IDS (%)": cpu_media,
        "Memória IDS (MB)": memoria_pico,
        "Inferência (ms/fluxo)": inferencia_ms,
        "TP": int(tp),
        "TN": int(tn),
        "FP": int(fp),
        "FN": int(fn),
    }


def executar(
    dataset_path: str,
    saida_csv: str,
    test_size: float = 0.20,
    random_state: int = 42,
    duracao_ids_segundos: int = 8,
) -> None:
    """Fluxo principal: treina, simula como IDS e salva CSV."""

    print("=" * 80)
    print(" [GERAÇÃO DE MÉTRICAS - MODELOS DE ML PARA IDS]")
    print("=" * 80)

    if not HAS_PSUTIL:
        print("⚠️  psutil não instalado. CPU e memória não serão medidos.")
        print("   Instale com: pip3 install psutil\n")

    if not os.path.exists(dataset_path):
        print(f"❌ Erro: dataset não encontrado: {dataset_path}")
        sys.exit(1)

    os.makedirs(os.path.dirname(saida_csv) or ".", exist_ok=True)

    print(f"\n📂 Dataset: {dataset_path}")
    df = pd.read_csv(dataset_path).dropna()
    if "label" not in df.columns:
        print("❌ Erro: coluna 'label' não encontrada!")
        sys.exit(1)

    df["label"] = df["label"].astype(int)
    X = df.drop(columns=["label"])
    y = df["label"]

    dist = y.value_counts().to_dict()
    print(f"   Total de registros : {len(df)}")
    print(f"   Features           : {list(X.columns)}")
    print(f"   Benignos (0)       : {dist.get(0, 0)}")
    print(f"   Brute Force (1)    : {dist.get(1, 0)}")

    if len(dist) < 2:
        print("❌ Erro: precisa das duas classes (0 e 1)!")
        sys.exit(1)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    print(f"\n   Treino : {len(X_train)} amostras")
    print(f"   Teste  : {len(X_test)} amostras\n")

    modelos = listar_modelos()
    print(f"🤖 Modelos: {', '.join(modelos.keys())}\n")
    print(f"⏱️  Cada modelo será testado como IDS por {duracao_ids_segundos} segundos\n")

    resultados = []
    for nome, clf in modelos.items():
        print(f"   ▶ Treinando {nome} ...")
        clf.fit(X_train, y_train)
        print(f"      Simulando como IDS por {duracao_ids_segundos}s ...")
        
        try:
            res = simular_como_ids(nome, clf, X_test, y_test, duracao_segundos=duracao_ids_segundos)
            resultados.append(res)
            print(f"      ✅ Acurácia: {res['Acurácia']*100:.2f}% | "
                  f"Precisão: {res['Precisão']*100:.2f}% | "
                  f"Recall: {res['Recall']*100:.2f}% | "
                  f"F1: {res['F1-Score']*100:.2f}% | "
                  f"CPU: {res['CPU IDS (%)']}% | "
                  f"Memória: {res['Memória IDS (MB)']} MB | "
                  f"Inf: {res['Inferência (ms/fluxo)']} ms/fluxo")
        except Exception as e:
            print(f"      ⚠️  {nome} falhou: {e}")
            print(f"      ⏩ Pulando...")

    if not resultados:
        print("❌ Nenhum modelo foi avaliado.")
        sys.exit(1)

    # Salvar CSV
    colunas = [
        "Modelo", "Acurácia", "Precisão", "Recall", "F1-Score",
        "CPU IDS (%)", "Memória IDS (MB)", "Inferência (ms/fluxo)",
        "TP", "TN", "FP", "FN"
    ]
    df_resultados = pd.DataFrame([
        {k: v for k, v in r.items() if k in colunas}
        for r in resultados
    ])
    df_resultados = df_resultados.sort_values("F1-Score", ascending=False)
    df_resultados.to_csv(saida_csv, index=False, encoding="utf-8")
    print(f"\n📄 CSV salvo em: {saida_csv}")

    # Tabela final no terminal
    print("\n" + "=" * 110)
    print(" [TABELA FINAL - MODELOS COMO IDS]")
    print("=" * 110)
    print(df_resultados.to_string(index=False))
    print("=" * 110)

    print("\n💡 Agora use o segundo script para gerar os gráficos a partir deste CSV:")
    print(f"   python3 script/03_treinamento/gerar_graficos_metricas.py --csv {saida_csv}")
    print("\n✅ Concluído!")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gera CSV com métricas de cada modelo executado como IDS."
    )
    parser.add_argument(
        "--dataset",
        default="datasets/dataset_final_tcc.csv",
        help="Caminho do CSV rotulado",
    )
    parser.add_argument(
        "--saida",
        default="documentos/resultados_comparativo/relatorio_modelos_ids.csv",
        help="Caminho do CSV de saída",
    )
    parser.add_argument(
        "--test-size", type=float, default=0.20,
        help="Proporção de teste (padrão: 0.20)",
    )
    parser.add_argument(
        "--seed", type=int, default=42,
        help="Seed aleatória (padrão: 42)",
    )
    parser.add_argument(
        "--duracao-ids", type=int, default=8,
        help="Segundos de simulação como IDS para cada modelo (padrão: 8)",
    )

    args = parser.parse_args()
    executar(args.dataset, args.saida, args.test_size, args.seed, args.duracao_ids)


if __name__ == "__main__":
    main()