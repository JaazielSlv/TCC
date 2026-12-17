"""Shared dataset validation and model serialization for the IDS candidates."""

from pathlib import Path

import joblib
import pandas as pd
from sklearn.base import ClassifierMixin

from .fluxo import FLOW_FEATURES


def train_and_save(
    dataset_path: Path,
    output_path: Path,
    algorithm: str,
    model: ClassifierMixin,
) -> None:
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset não encontrado: {dataset_path}")

    dataset = pd.read_csv(dataset_path)
    if "label" not in dataset.columns:
        raise ValueError("O dataset precisa conter a coluna 'label'.")

    row_count = len(dataset)
    dataset = dataset.dropna()
    if len(dataset) != row_count:
        print(f"Aviso: {row_count - len(dataset)} linhas com valores ausentes foram removidas.")
    if dataset.empty:
        raise ValueError("O dataset não contém linhas completas para treinamento.")

    numeric_labels = pd.to_numeric(dataset["label"], errors="raise")
    if not numeric_labels.isin([0, 1]).all():
        raise ValueError("A coluna 'label' deve conter somente os valores 0 e 1.")
    labels = numeric_labels.astype(int)
    if set(labels.unique()) != {0, 1}:
        raise ValueError("O treinamento requer exemplos das classes 0 e 1.")

    features = dataset.drop(columns=["label"])
    missing_features = [name for name in FLOW_FEATURES if name not in features.columns]
    unexpected_features = [
        name for name in features.columns if name not in FLOW_FEATURES
    ]
    if missing_features or unexpected_features:
        raise ValueError(
            "As colunas de features não correspondem ao formato do IDS. "
            f"Ausentes: {missing_features}; inesperadas: {unexpected_features}."
        )
    features = features.loc[:, list(FLOW_FEATURES)]
    features = features.apply(pd.to_numeric, errors="raise")
    if features.empty:
        raise ValueError("O dataset não contém features para treinamento.")

    model.fit(features, labels)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "algorithm": algorithm,
            "model": model,
            "features": list(features.columns),
        },
        output_path,
    )
    print(f"Algoritmo: {algorithm}")
    print(f"Amostras de treino: {len(dataset)}")
    print(f"Modelo salvo em: {output_path}")
