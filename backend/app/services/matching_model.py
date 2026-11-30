from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FEATURE_NAMES = (
    "skill_overlap",
    "experience_fit",
    "semantic_similarity",
    "semantic_available",
)


@dataclass(frozen=True)
class LogisticModel:
    weights: tuple[float, ...]
    bias: float
    version: str = "logistic-v1"

    def probability(self, features: list[float]) -> float:
        if len(features) != len(self.weights):
            raise ValueError("Feature vector does not match model dimensions")
        logit = self.bias + sum(
            weight * feature for weight, feature in zip(self.weights, features, strict=True)
        )
        logit = max(-40.0, min(40.0, logit))
        return 1.0 / (1.0 + math.exp(-logit))


def build_features(
    skill_overlap: float,
    experience_fit: float,
    semantic_similarity: float | None,
) -> list[float]:
    semantic_available = semantic_similarity is not None
    semantic_value = semantic_similarity if semantic_available else 0.0
    values = [
        float(skill_overlap),
        float(experience_fit),
        float(semantic_value),
        float(semantic_available),
    ]
    if any(not math.isfinite(value) or value < 0.0 or value > 1.0 for value in values):
        raise ValueError("Matching features must be finite values in [0, 1]")
    return values


def fit_logistic_regression(
    features: list[list[float]],
    labels: list[int],
    *,
    learning_rate: float = 0.1,
    epochs: int = 1500,
    l2: float = 0.01,
) -> LogisticModel:
    if not features or len(features) != len(labels):
        raise ValueError("Training features and labels must have equal non-zero lengths")
    if any(label not in (0, 1) for label in labels) or len(set(labels)) != 2:
        raise ValueError("Training requires both binary classes (0 and 1)")
    width = len(FEATURE_NAMES)
    if any(len(row) != width for row in features):
        raise ValueError(f"Every feature row must contain {width} values")
    if learning_rate <= 0 or epochs < 1 or l2 < 0:
        raise ValueError("Invalid training parameters")

    weights = [0.0] * width
    bias = 0.0
    count = float(len(labels))
    for _ in range(epochs):
        weight_gradients = [0.0] * width
        bias_gradient = 0.0
        for row, label in zip(features, labels, strict=True):
            logit = bias + sum(w * value for w, value in zip(weights, row, strict=True))
            logit = max(-40.0, min(40.0, logit))
            error = (1.0 / (1.0 + math.exp(-logit))) - label
            bias_gradient += error
            for index, value in enumerate(row):
                weight_gradients[index] += error * value
        bias -= learning_rate * bias_gradient / count
        for index in range(width):
            gradient = weight_gradients[index] / count + l2 * weights[index]
            weights[index] -= learning_rate * gradient

    return LogisticModel(tuple(weights), bias)


def split_train_test(
    features: list[list[float]],
    labels: list[int],
    *,
    test_fraction: float = 0.2,
    seed: int = 42,
) -> tuple[list[list[float]], list[int], list[list[float]], list[int]]:
    if len(features) != len(labels):
        raise ValueError("Training features and labels must have equal lengths")
    if not 0.1 <= test_fraction <= 0.4:
        raise ValueError("test_fraction must be between 0.1 and 0.4")
    by_label: dict[int, list[int]] = {0: [], 1: []}
    for index, label in enumerate(labels):
        if label not in by_label:
            raise ValueError("Labels must be binary values 0 or 1")
        by_label[label].append(index)
    if min(len(by_label[0]), len(by_label[1])) < 5:
        raise ValueError("At least five examples per class are needed for evaluation")

    rng = random.Random(seed)
    train_indices: list[int] = []
    test_indices: list[int] = []
    for label_indices in by_label.values():
        rng.shuffle(label_indices)
        test_count = max(1, round(len(label_indices) * test_fraction))
        test_indices.extend(label_indices[:test_count])
        train_indices.extend(label_indices[test_count:])
    rng.shuffle(train_indices)
    rng.shuffle(test_indices)
    return (
        [features[i] for i in train_indices],
        [labels[i] for i in train_indices],
        [features[i] for i in test_indices],
        [labels[i] for i in test_indices],
    )


def classification_metrics(
    labels: list[int], probabilities: list[float], *, threshold: float = 0.5
) -> dict[str, int | float]:
    if len(labels) != len(probabilities) or not labels:
        raise ValueError("Evaluation labels and predictions must have equal non-zero lengths")
    predictions = [int(value >= threshold) for value in probabilities]
    tp = sum(actual == 1 and predicted == 1 for actual, predicted in zip(labels, predictions, strict=True))
    tn = sum(actual == 0 and predicted == 0 for actual, predicted in zip(labels, predictions, strict=True))
    fp = sum(actual == 0 and predicted == 1 for actual, predicted in zip(labels, predictions, strict=True))
    fn = sum(actual == 1 and predicted == 0 for actual, predicted in zip(labels, predictions, strict=True))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "threshold": threshold,
        "accuracy": (tp + tn) / len(labels),
        "precision": precision,
        "recall": recall,
        "f1": (2 * precision * recall / (precision + recall)) if precision + recall else 0.0,
        "true_positive": tp,
        "true_negative": tn,
        "false_positive": fp,
        "false_negative": fn,
        "test_examples": len(labels),
    }


def save_model(model: LogisticModel, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": model.version,
                "features": list(FEATURE_NAMES),
                "weights": list(model.weights),
                "bias": model.bias,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def load_model(path: Path) -> LogisticModel | None:
    if not path.is_file():
        return None
    try:
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read matching model at {path}") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("features") != list(FEATURE_NAMES)
        or not isinstance(payload.get("weights"), list)
        or len(payload["weights"]) != len(FEATURE_NAMES)
        or not all(isinstance(value, (int, float)) for value in payload["weights"])
        or not isinstance(payload.get("bias"), (int, float))
        or not all(math.isfinite(float(value)) for value in payload["weights"])
        or not math.isfinite(float(payload["bias"]))
    ):
        raise RuntimeError(f"Matching model at {path} has an invalid format")
    return LogisticModel(
        tuple(float(value) for value in payload["weights"]),
        float(payload["bias"]),
        str(payload.get("version") or "logistic-v1"),
    )
