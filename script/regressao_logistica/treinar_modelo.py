#!/usr/bin/env python3
"""Train and save the standalone Logistic Regression IDS model."""

import argparse
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from script.regressao_logistica.runtime.treinamento import train_and_save

DEFAULT_MODEL = Path(__file__).with_name("model.joblib")


def main() -> None:
    parser = argparse.ArgumentParser(description="Treina o IDS Regressão Logística.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("datasets/dataset_final_tcc.csv"),
        help="CSV rotulado usado no treinamento.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_MODEL,
        help="Caminho do modelo serializado.",
    )
    args = parser.parse_args()

    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=1000, random_state=42),
    )
    train_and_save(args.dataset, args.output, "Regressão Logística", model)


if __name__ == "__main__":
    main()
