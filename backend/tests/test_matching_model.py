import json

import pytest

from app.services.matching_model import (
    LogisticModel,
    build_features,
    classification_metrics,
    load_model,
    save_model,
    split_train_test,
)
from scripts.train_matching_classifier import train_and_evaluate


def test_evaluation_split_is_reproducible_and_preserves_both_classes():
    features = [
        [float(label), 0.5, 0.0, 0.0]
        for label in (0, 1)
        for _ in range(10)
    ]
    labels = [label for label in (0, 1) for _ in range(10)]

    first = split_train_test(features, labels, seed=7)
    second = split_train_test(features, labels, seed=7)

    assert first == second
    assert len(first[2]) == 4
    assert set(first[3]) == {0, 1}


def test_training_script_writes_holdout_metrics_and_reusable_model(tmp_path):
    rows = []
    for label in (0, 1):
        for _ in range(10):
            rows.append(
                {
                    "label": label,
                    "skill_overlap": label,
                    "experience_fit": 0.2 + 0.6 * label,
                    "semantic_similarity": None,
                }
            )
    dataset = tmp_path / "labels.jsonl"
    dataset.write_text(
        "\n".join(json.dumps(row) for row in rows),
        encoding="utf-8",
    )
    model_path = tmp_path / "model.json"
    metrics_path = tmp_path / "metrics.json"

    report = train_and_evaluate(dataset, model_path, metrics_path, seed=13)

    assert report["total_examples"] == 20
    assert report["test_examples"] == 4
    assert 0.0 <= report["accuracy"] <= 1.0
    assert 0.0 <= report["precision"] <= 1.0
    assert 0.0 <= report["recall"] <= 1.0
    assert json.loads(metrics_path.read_text(encoding="utf-8")) == report
    model = load_model(model_path)
    assert model is not None
    assert model.probability(build_features(1.0, 0.8, None)) > model.probability(
        build_features(0.0, 0.2, None)
    )


def test_model_load_rejects_malformed_file(tmp_path):
    model_path = tmp_path / "bad-model.json"
    model_path.write_text('{"weights": [1]}', encoding="utf-8")

    with pytest.raises(RuntimeError, match="invalid format"):
        load_model(model_path)


def test_training_rejects_non_binary_labels(tmp_path):
    dataset = tmp_path / "invalid.jsonl"
    dataset.write_text(
        '{"label":1.5,"skill_overlap":0.5,"experience_fit":0.5,'
        '"semantic_similarity":null}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Invalid training row"):
        train_and_evaluate(
            dataset,
            tmp_path / "model.json",
            tmp_path / "metrics.json",
        )


def test_classifier_metrics_cover_zero_denominator_cases():
    metrics = classification_metrics([0, 0], [0.1, 0.2])

    assert metrics["accuracy"] == 1.0
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0


def test_save_model_round_trip(tmp_path):
    model = LogisticModel((0.2, 0.3, 0.4, 0.5), -0.1)
    path = tmp_path / "classifier.json"

    save_model(model, path)

    assert load_model(path) == model
