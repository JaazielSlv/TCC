#!/usr/bin/env python3
"""Run the standalone Logistic Regression IDS."""

from pathlib import Path

from script.regressao_logistica.runtime.deteccao import run_detector


if __name__ == "__main__":
    run_detector(
        default_model=Path(__file__).with_name("model.joblib"),
        description="IDS SSH baseado em Regressão Logística.",
    )
