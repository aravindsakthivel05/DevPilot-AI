"""One request ledger shared by retrieval, selection, generation and review."""

import functools
import time
from contextvars import ContextVar
from dataclasses import dataclass, field

CURRENT = ContextVar("qa_question_budget", default=None)


class BudgetExhausted(ValueError):
    pass


@dataclass
class QuestionBudget:
    clock: object = time.monotonic
    seconds: float = 600
    max_calls: int = 5
    calls: list = field(default_factory=list)
    stopping_reason: str | None = None

    def __post_init__(self):
        self.deadline = self.clock() + self.seconds

    def remaining(self):
        return max(0.0, self.deadline - self.clock())

    def check(self, calls_needed=1):
        reason = (
            "deadline_exhausted"
            if not self.remaining()
            else "provider_call_budget_exhausted"
            if len(self.calls) + calls_needed > self.max_calls
            else None
        )
        if reason:
            self.stopping_reason = reason
            raise BudgetExhausted(reason)

    def begin(self, endpoint, configured_timeout):
        self.check()
        timeout = min(180.0, configured_timeout, self.remaining())
        self.calls.append({"endpoint": endpoint, "timeout_seconds": timeout})
        return timeout

    def summary(self):
        return {
            "provider_calls": len(self.calls),
            "max_provider_calls": self.max_calls,
            "deadline_seconds": self.seconds,
            "remaining_seconds": round(self.remaining(), 3),
            "calls": list(self.calls),
            "stopping_reason": self.stopping_reason,
        }


def question_scope(function):
    @functools.wraps(function)
    def wrapped(*args, **kwargs):
        if CURRENT.get() is not None:
            return function(*args, **kwargs)
        # Orchestrated callers may have completed retrieval before entering here.
        started = kwargs.get("start")
        if started is None and function.__name__ == "answer_from_evidence" and len(args) > 7:
            started = args[7]
        elapsed = max(0.0, time.perf_counter() - started) if started is not None else 0.0
        budget = QuestionBudget(seconds=max(0.0, 600 - elapsed))
        token = CURRENT.set(budget)
        try:
            result = function(*args, **kwargs)
            if isinstance(result, dict):
                diagnostic = result.setdefault("generation_diagnostics", {})
                diagnostic["question_budget"] = budget.summary()
                # The transport ledger includes failed calls and embedding/selection calls.
                diagnostic["provider_calls"] = len(budget.calls)
            return result
        finally:
            CURRENT.reset(token)

    return wrapped


def deadline_post(timeout, base_url, url, payload, headers):
    """Cancel the whole HTTP operation, including a slowly streaming response."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    import httpx

    async def post():
        try:
            async with asyncio.timeout(timeout):
                async with httpx.AsyncClient(timeout=timeout) as client:
                    return await client.post(url, json=payload, headers=headers)
        except TimeoutError as exc:
            raise httpx.TimeoutException(
                "Provider request exceeded its total time allowance."
            ) from exc

    def run():
        return asyncio.run(post())

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return run()
    # Sync entry points can also be called by an async route. The worker owns
    # its event loop, whose timeout cancels and closes the HTTP request.
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(run).result()
