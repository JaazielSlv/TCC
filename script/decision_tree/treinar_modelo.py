#!/usr/bin/env python3
"""Train and save the standalone Decision Tree IDS model."""

import argparse
from pathlib import Path

from sklearn.tree import DecisionTreeClassifier

from script.decision_tree.runtime.treinamento import train_and_save

DEFAULT_MODEL = Path(__file__).with_name("model.joblib")


def main() -> None:
    parser = argparse.ArgumentParser(description="Treina o IDS Decision Tree.")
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

    model = DecisionTreeClassifier(
        criterion="gini",
        max_depth=6,
        min_samples_split=5,
        min_samples_leaf=3,
        random_state=42,
    )
    train_and_save(args.dataset, args.output, "Decision Tree", model)


if __name__ == "__main__":
    main()
