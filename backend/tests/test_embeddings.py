from app.services import embeddings
from app.services.llm.base import LLMUnavailableError


def test_embeddings_fall_back_to_next_configured_provider(monkeypatch):
    class Unavailable:
        name = "offline"

        def embed_texts(self, texts):
            raise LLMUnavailableError("unavailable")

    class Working:
        name = "working"
        calls = 0

        def embed_texts(self, texts):
            self.calls += 1
            return [[1.0, 0.0], [1.0, 0.0]]

    working = Working()
    embeddings._embedding_cache.clear()
    monkeypatch.setattr(
        embeddings,
        "_configured_providers",
        lambda: [Unavailable(), working],
    )

    result = embeddings.semantic_similarity_scores(
        "candidate text", ["matching job text"]
    )

    assert result == [1.0]
    assert working.calls == 1


def test_empty_resume_does_not_call_embedding_provider(monkeypatch):
    def fail_if_called():
        raise AssertionError("provider should not be initialized")

    monkeypatch.setattr(embeddings, "_configured_providers", fail_if_called)

    assert embeddings.semantic_similarity_scores("", ["job text"]) == [None]
