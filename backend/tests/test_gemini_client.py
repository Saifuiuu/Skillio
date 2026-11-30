from app.services.llm.gemini import GeminiClient


def test_generate_json_uses_json_schema_and_parses_candidate(monkeypatch):
    client = GeminiClient(api_key="test-key", model="gemini-test")
    requests = []

    def fake_post(url, payload):
        requests.append((url, payload))
        return {
            "candidates": [
                {"content": {"parts": [{"text": '{"skills":["python"]}'}]}}
            ]
        }

    monkeypatch.setattr(client, "_post", fake_post)
    schema = {"type": "object", "properties": {"skills": {"type": "array"}}}

    result = client.generate_json("system", "prompt", schema)

    assert result == {"skills": ["python"]}
    assert requests[0][0].endswith("/models/gemini-test:generateContent")
    assert requests[0][1]["generationConfig"]["responseJsonSchema"] == schema


def test_embed_texts_parses_batches(monkeypatch):
    client = GeminiClient(
        api_key="test-key",
        model="gemini-test",
        embedding_model="embedding-test",
    )
    requests = []

    def fake_post(url, payload):
        requests.append((url, payload))
        return {"embeddings": [{"values": [1, 0]}, {"values": [0, 1]}]}

    monkeypatch.setattr(client, "_post", fake_post)

    embeddings = client.embed_texts(["first", "second"])

    assert embeddings == [[1.0, 0.0], [0.0, 1.0]]
    assert requests[0][0].endswith(
        "/models/embedding-test:batchEmbedContents"
    )
    assert requests[0][1]["requests"][0]["content"]["parts"][0]["text"] == "first"
