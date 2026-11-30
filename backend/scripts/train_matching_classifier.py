
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.matching_model import (
    FEATURE_NAMES,
    LogisticModel,
    build_features,
    classification_metrics,
    fit_logistic_regression,
    save_model,
    split_train_test,
)


def _load_dataset(path: Path) -> tuple[list[list[float]], list[int]]:
    features: list[list[float]] = []
    labels: list[int] = []
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                row: Any = json.loads(line)
                label = row["label"]
                if (
                    isinstance(label, bool)
                    or not isinstance(label, (int, float))
                    or label not in (0, 1)
                ):
                    raise ValueError("label must be numeric 0 or 1")
                labels.append(int(label))
                features.append(
                    build_features(
                        float(row["skill_overlap"]),
                        float(row["experience_fit"]),
                        (
                            float(row["semantic_similarity"])
                            if row.get("semantic_similarity") is not None
                            else None
                        ),
                    )
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"Invalid training row at {path}:{line_number}"
                ) from exc
    if len(set(labels)) != 2:
        raise ValueError("Dataset must include both label values 0 and 1")
    return features, labels


def train_and_evaluate(
    input_path: Path, model_path: Path, metrics_path: Path, *, seed: int = 42
) -> dict[str, int | float | str]:
    features, labels = _load_dataset(input_path)
    train_x, train_y, test_x, test_y = split_train_test(
        features, labels, seed=seed
    )
    evaluation_model = fit_logistic_regression(train_x, train_y)
    probabilities = [evaluation_model.probability(row) for row in test_x]
    metrics = classification_metrics(test_y, probabilities)

    production_model: LogisticModel = fit_logistic_regression(features, labels)
    save_model(production_model, model_path)
    report: dict[str, int | float | str] = {
        "created_at": datetime.now(UTC).isoformat(),
        "dataset": input_path.name,
        "total_examples": len(labels),
        "training_examples": len(train_y),
        "test_examples": len(test_y),
        "positive_examples": sum(labels),
        "negative_examples": len(labels) - sum(labels),
        "split_seed": seed,
        "feature_names": ", ".join(FEATURE_NAMES),
        "model_version": production_model.version,
        **metrics,
    }
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Labeled JSONL dataset")
    parser.add_argument(
        "--model-out",
        type=Path,
        default=Path("models/matching_classifier.json"),
    )
    parser.add_argument(
        "--metrics-out", type=Path, default=Path("models/matching_metrics.json")
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = train_and_evaluate(
        args.input, args.model_out, args.metrics_out, seed=args.seed
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
