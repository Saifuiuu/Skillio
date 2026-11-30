# Match classifier training

The matching API combines skill overlap and experience fit with semantic
similarity when the configured embedding provider is available. The optional
logistic classifier is loaded only from `MATCH_CLASSIFIER_MODEL_PATH`; without
a trained model, matching continues without classifier predictions.

## Labeled data

Prepare a UTF-8 JSON Lines file with one labeled resume/job pair per line. Each
row contains only the classifier feature values and a binary relevance label:

```json
{"skill_overlap":0.8,"experience_fit":1.0,"semantic_similarity":0.72,"label":1}
{"skill_overlap":0.1,"experience_fit":0.3,"semantic_similarity":0.18,"label":0}
```

`skill_overlap`, `experience_fit`, and non-null `semantic_similarity` must be
between 0 and 1. Set `semantic_similarity` to `null` when it was unavailable.
Use `label: 1` for a relevant match and `label: 0` for a non-relevant match.
The evaluation requires at least five labeled examples in each class. Use
consented, representative examples and keep resume text, names, contact details,
and other direct identifiers out of the training file.

## Train and evaluate

From the `backend` directory, run:

```sh
python -m scripts.train_matching_classifier --input path/to/matches.jsonl
```

The script holds out a stratified test split, prints and saves accuracy,
precision, recall, and F1, then fits the production model on the full dataset.
By default, the model and metrics are written to `models/matching_classifier.json`
and `models/matching_metrics.json`. The metrics describe the held-out split;
they are meaningful only when the labels and dataset reflect the intended use.

Set `MATCH_CLASSIFIER_MODEL_PATH` to the model path before starting the backend.
An absent model is supported; a malformed model is reported as a startup error
rather than silently ignored. No trained model or real evaluation metrics are
included until an authorized labeled dataset is provided.
