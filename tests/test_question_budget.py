"""All provider stages share a ledger and a remaining wall-clock allowance."""

import pytest

from backend import providers
from backend.rag.question_budget import CURRENT, BudgetExhausted, QuestionBudget, question_scope


def test_clock_call_limit_and_timeout_caps():
    now = [100.0]
    budget = QuestionBudget(clock=lambda: now[0])
    assert budget.begin("selection", 300) == 180
    now[0] += 590
    assert budget.begin("generation", 180) == 10
    now[0] += 10
    with pytest.raises(BudgetExhausted, match="deadline"):
        budget.begin("review", 180)
    assert len(budget.calls) == 2
    budget = QuestionBudget()
    for _ in range(5):
        budget.begin("any-stage", 180)
    with pytest.raises(BudgetExhausted, match="provider_call"):
        budget.begin("sixth", 180)
    assert len(budget.calls) == 5
    with pytest.raises(BudgetExhausted):
        budget.check(2)


def test_nested_scope_shares_ledger_and_resets_after_error():
    @question_scope
    def inner():
        CURRENT.get().begin("review", 180)
        return {}

    @question_scope
    def outer():
        CURRENT.get().begin("selection", 180)
        return inner()

    result = outer()
    assert result["generation_diagnostics"]["provider_calls"] == 2
    assert CURRENT.get() is None

    @question_scope
    def fails():
        raise OSError("fixture")

    with pytest.raises(OSError):
        fails()
    assert CURRENT.get() is None


@pytest.mark.parametrize("native", [False, True])
def test_transport_failed_calls_and_waiting_for_local_lock_consume_same_budget(monkeypatch, native):
    monkeypatch.setenv("DEVPILOT_PROVIDER_TIMEOUT_SECONDS", "180")
    monkeypatch.setattr(
        providers,
        "provider_settings",
        lambda: {
            "base_url": "http://fixture/v1",
            "embedding_base_url": "",
            "api_key": "",
            "model": "fixture",
        },
    )
    monkeypatch.setattr(
        providers, "_ollama_native_url", lambda cfg: "http://fixture/api/chat" if native else None
    )
    now, timeouts = [0.0], []
    budget = QuestionBudget(clock=lambda: now[0])

    class Lock:
        def acquire(self, timeout=None):
            now[0] += 590
            return True

        def release(self):
            pass

    class Client:
        def post(self, *args, **kwargs):
            raise OSError("fixture failure")

    def client(timeout, base_url):
        timeouts.append(timeout)
        return Client()

    monkeypatch.setattr(providers, "_LOCAL_GENERATION", Lock())
    monkeypatch.setattr(
        "backend.rag.question_budget.deadline_post",
        lambda timeout, base_url, url, payload, headers: client(timeout, base_url).post(
            url, json=payload, headers=headers
        ),
    )
    token = CURRENT.set(budget)
    try:
        with pytest.raises(OSError, match="fixture failure"):
            providers.request("chat/completions", {"model": "fixture", "messages": []})
        assert timeouts == [10 if native else 180]
        assert len(budget.calls) == 1
        now[0] = 600
        with pytest.raises(BudgetExhausted):
            providers.request("chat/completions", {"model": "fixture", "messages": []})
        assert len(budget.calls) == 1
    finally:
        CURRENT.reset(token)


@pytest.mark.parametrize("inside_loop", [False, True])
def test_total_request_timeout_cancels_stream_and_closes_client(monkeypatch, inside_loop):
    import asyncio

    import httpx

    from backend.rag.question_budget import deadline_post

    events = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            events.append("closed")

        async def post(self, *args, **kwargs):
            try:
                # Unlike per-read timeout, total allowance expires despite progress.
                while True:
                    await asyncio.sleep(0.001)
            finally:
                events.append("cancelled")

    monkeypatch.setattr(httpx, "AsyncClient", Client)

    def call():
        with pytest.raises(httpx.TimeoutException, match="total time"):
            deadline_post(0.01, "http://fixture", "http://fixture/chat", {}, {})

    async def caller():
        call()

    if inside_loop:
        asyncio.run(caller())
    else:
        call()
    assert events == ["cancelled", "closed"]
