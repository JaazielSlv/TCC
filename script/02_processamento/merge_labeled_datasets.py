#!/usr/bin/env python3
"""Combina múltiplos arquivos CSV de features rotuladas em um dataset consolidado.

Uso:
    python3 script/02_processamento/merge_labeled_datasets.py \
        --legitimo datasets/*legitimo*.csv \
        --malicioso datasets/*bruteforce*.csv \
        --saida datasets/dataset_final_tcc.csv
"""

import argparse
import csv
import glob
import os
import sys
from typing import List, Tuple


def ler_csv_com_label_garantido(caminho: str, forcar_label: str = "") -> Tuple[List[str], List[List[str]]]:
    with open(caminho, "r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            return [], []
        linhas = list(reader)

        if forcar_label != "":
            label_idx = header.index("label") if "label" in header else -1
            for linha in linhas:
                if label_idx != -1:
                    linha[label_idx] = forcar_label
                else:
                    linha.append(forcar_label)

        return header, linhas


def expandir_caminhos(lista_padroes: List[str]) -> List[str]:
    arquivos_expandidos = []
    for item in lista_padroes:
        matches = glob.glob(item)
        if matches:
            arquivos_expandidos.extend(matches)
        elif os.path.exists(item):
            arquivos_expandidos.append(item)
    return sorted(list(set(arquivos_expandidos)))


def mesclar(arquivos_legitimos: List[str], arquivos_maliciosos: List[str], saida: str) -> None:
    legit_files = expandir_caminhos(arquivos_legitimos)
    malic_files = expandir_caminhos(arquivos_maliciosos)

    header_final = None
    todas_linhas_legitimas = []
    todas_linhas_maliciosas = []

    for f in legit_files:
        if not os.path.exists(f):
            continue
        header, linhas = ler_csv_com_label_garantido(f, forcar_label="0")
        if header and not header_final:
            header_final = header
        todas_linhas_legitimas.extend(linhas)

    for f in malic_files:
        if not os.path.exists(f):
            continue
        header, linhas = ler_csv_com_label_garantido(f, forcar_label="1")
        if header and not header_final:
            header_final = header
        todas_linhas_maliciosas.extend(linhas)

    if not header_final:
        print("❌ Erro: nenhum arquivo CSV válido foi fornecido.")
        print(f"   Arquivos legítimos buscados: {arquivos_legitimos}")
        print(f"   Arquivos maliciosos buscados: {arquivos_maliciosos}")
        sys.exit(1)

    total_legit = len(todas_linhas_legitimas)
    total_malic = len(todas_linhas_maliciosas)
    total_geral = total_legit + total_malic

    if total_geral == 0:
        print("❌ Erro: nenhum fluxo encontrado para mesclar.")
        sys.exit(1)

    os.makedirs(os.path.dirname(saida) or ".", exist_ok=True)

    with open(saida, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header_final)
        writer.writerows(todas_linhas_legitimas)
        writer.writerows(todas_linhas_maliciosas)

    print("==============================================================================")
    print(" [CONSOLIDAÇÃO DE DATASET CONCLUÍDA]")
    print(f" Arquivo final gerado        : {saida}")
    print(f" Total de fluxos Benignos (0): {total_legit} ({round((total_legit/total_geral)*100, 2)}%)")
    print(f" Total de fluxos BruteForce(1): {total_malic} ({round((total_malic/total_geral)*100, 2)}%)")
    print(f" Total Geral de Amostras     : {total_geral}")
    print("==============================================================================")


def main() -> None:
    parser = argparse.ArgumentParser(description="Mescla datasets rotulados para treino do modelo.")
    parser.add_argument("--legitimo", nargs="+", required=True, help="Lista de CSVs ou padrão glob benignos.")
    parser.add_argument("--malicioso", nargs="+", required=True, help="Lista de CSVs ou padrão glob de Brute Force.")
    parser.add_argument("--saida", default="datasets/dataset_final_tcc.csv", help="Caminho do CSV combinado.")
    args = parser.parse_args()

    mesclar(args.legitimo, args.malicioso, args.saida)


if __name__ == "__main__":
    main()

