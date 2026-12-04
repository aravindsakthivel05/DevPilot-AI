import httpx

from backend import main, providers
from backend.config import provider_settings


def test_local_comparison_pins_snapshot_and_model(client, repo, monkeypatch):
    monkeypatch.setenv("DEVPILOT_LLM_BASE_URL", "https://configured.invalid/v1")
    monkeypatch.setenv("DEVPILOT_LLM_MODEL", "configured-model")
    monkeypatch.setenv("DEVPILOT_API_KEY", "fixture-key")
    monkeypatch.setenv("DEVPILOT_EMBEDDING_MODEL", "fixture-embedding")
    calls = []
    http_client = httpx.Client

    def responder(request):
        calls.append((str(request.url), request.headers.get("Authorization")))
        return httpx.Response(200)

    monkeypatch.setattr(
        main.httpx,
        "Client",
        lambda **kw: http_client(transport=httpx.MockTransport(responder), **kw),
    )

    def answer(repo_id, question, **settings):
        provider = provider_settings()
        assert repo_id == repo["id"]
        assert question == "Explain shipping_quote" and settings["use_ontology"]
        assert settings["use_model"]
        assert provider["api_key"] == provider["embedding_model"] == ""
        assert providers._ollama_native_url(provider) == "http://127.0.0.1:11435/api/chat"
        return {"snapshot": repo["fingerprint"], "model": provider["model"], "answer": "fixture"}

    monkeypatch.setattr(main, "answer", answer)
    path = f"/api/repositories/{repo['id']}/compare-model"
    body = {
        "question": "Explain shipping_quote",
        "model": "qwen3-saluki",
        "snapshot": repo["fingerprint"],
        "use_ontology": True,
    }
    assert client.post(path, json={**body, "snapshot": "stale"}).status_code == 409
    assert client.post(path, json={**body, "model": "other"}).status_code == 422
    assert not calls
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["model"] == "qwen3-saluki"
    assert calls == [
        ("http://127.0.0.1:11435/api/show", None),
        ("http://127.0.0.1:11435/api/generate", None),
    ]
    assert provider_settings()["model"] == "configured-model"
