# ==========================================
# AISTYCARE - AI ERROR HANDLING & RECOVERY TEST
# Roadmap 2.7.6 [Section 9.2.6]
# ==========================================
#
# Fully offline. The DeepSeek HTTP session is replaced with a fake, so
# no network request is made and no API key is needed or printed.

import requests

from ai.conversation_engine import ConversationEngine
from ai.deepseek_client import DeepSeekClient


MESSAGES = [
    {"role": "system", "content": "You are a test."},
    {"role": "user", "content": "Hello"},
]


class FakeHTTPResponse:
    def __init__(self, status=200, body=None, json_error=False):
        self.status_code = status
        self._body = body
        self._json_error = json_error

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(
                f"{self.status_code} error", response=self
            )

    def json(self):
        if self._json_error:
            raise ValueError("invalid json")
        return self._body


class FakeSession:
    """Returns (or raises) a prepared outcome for each post()."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.posts = 0

    def post(self, url, json=None, timeout=None):
        self.posts += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self):
        pass


def offline_client(outcomes):
    client = DeepSeekClient()
    client.session = FakeSession(outcomes)
    client.initialized = True
    return client


def good_body(text="Hi there.", finish="stop"):
    return {
        "choices": [{"message": {"content": text}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
    }


class FakePipeline:
    def prepare(self, conversation_id, current_message):
        return {"success": True, "history": [], "memory_context": ""}


class FakeMemory:
    def __init__(self):
        self.messages = []

    def create_conversation(self, title=None):
        return 1

    def store_message(self, conversation_id, role, content):
        self.messages.append((role, content))


def engine_for(client, attempts=2):
    engine = ConversationEngine(
        ai_client=client,
        context_pipeline=FakePipeline(),
        memory_service=FakeMemory(),
        max_provider_attempts=attempts,
        retry_delay_seconds=0,
    )
    assert engine.initialize()["success"] is True
    return engine


def run_tests():

    print("\n==========================================")
    print("TEST: AI ERROR HANDLING & RECOVERY (2.7.6 / 9.2.6)")
    print("==========================================\n")

    # ------------------------------------------
    # TEST 1: DeepSeek client success path (offline)
    # ------------------------------------------

    print("[TEST 1] DeepSeek client success (offline)...")

    client = offline_client([FakeHTTPResponse(200, good_body())])
    result = client.generate_response(MESSAGES)
    print(result)
    assert result["success"] is True
    assert result["response"] == "Hi there."
    assert result["finish_reason"] == "stop"
    assert result["usage"]["total_tokens"] == 5

    print("Client success passed.")

    # ------------------------------------------
    # TEST 2: DeepSeek client failure classification
    # ------------------------------------------

    print("\n[TEST 2] DeepSeek client failure classification...")

    cases = [
        ("timeout", requests.exceptions.Timeout("slow"), True),
        ("connection", requests.exceptions.ConnectionError("down"), True),
        ("http 429", FakeHTTPResponse(429), True),
        ("http 500", FakeHTTPResponse(500), True),
        ("http 503", FakeHTTPResponse(503), True),
        ("http 400", FakeHTTPResponse(400), False),
        ("http 401", FakeHTTPResponse(401), False),
        ("http 402", FakeHTTPResponse(402), False),
        ("invalid json", FakeHTTPResponse(200, json_error=True), False),
        ("no choices", FakeHTTPResponse(200, {"choices": []}), False),
        ("null content", FakeHTTPResponse(200, {"choices": [{"message": {"content": None}}]}), False),
        ("empty content", FakeHTTPResponse(200, good_body("   ")), False),
    ]
    for name, outcome, retryable in cases:
        result = offline_client([outcome]).generate_response(MESSAGES)
        print(f"  {name}: retryable={result.get('retryable')} error={result.get('error')!r}")
        assert result["success"] is False, name
        assert result["response"] is None, name
        assert result["retryable"] is retryable, name
        assert isinstance(result["error"], str) and result["error"], name
        assert "Bearer" not in result["error"], name

    print("Failure classification passed.")

    # ------------------------------------------
    # TEST 3: Client input and state validation
    # ------------------------------------------

    print("\n[TEST 3] Client input and state validation...")

    uninitialized = DeepSeekClient()
    assert uninitialized.generate_response(MESSAGES)["success"] is False

    client = offline_client([])
    for bad in ("", "   ", [], [{"role": "user", "content": "x"}],
                [{"role": "system", "content": "s"}, {"role": "hacker", "content": "x"}],
                [{"role": "system", "content": "s"}, {"role": "user", "content": ""}], 42):
        result = client.generate_response(bad)
        assert result["success"] is False, bad
        assert result["retryable"] is False, bad
    assert client.session.posts == 0, "Invalid input must not reach the network."

    print("Input and state validation passed.")

    # ------------------------------------------
    # TEST 4: Engine retries a transient failure then succeeds
    # ------------------------------------------

    print("\n[TEST 4] Engine retry after a transient failure...")

    client = offline_client([
        requests.exceptions.Timeout("slow"),
        FakeHTTPResponse(200, good_body("Recovered!")),
    ])
    result = engine_for(client).process_message("Hello")
    print(result)
    assert result["success"] is True
    assert result["response"] == "Recovered!"
    assert result["provider_attempts"] == 2
    assert client.session.posts == 2

    print("Transient retry passed.")

    # ------------------------------------------
    # TEST 5: Engine does not retry permanent failures
    # ------------------------------------------

    print("\n[TEST 5] No retry for permanent failures...")

    client = offline_client([FakeHTTPResponse(401), FakeHTTPResponse(200, good_body())])
    result = engine_for(client, attempts=3).process_message("Hello")
    print(result)
    assert result["success"] is False
    assert result["provider_attempts"] == 1
    assert client.session.posts == 1
    assert result["retryable"] is False
    # Provider failures (even permanent ones) get the "try again later" reply.
    assert result["fallback_response"] == ConversationEngine.FALLBACK_RETRY_LATER

    # A response rejected by processing gets the generic reply instead.
    client = offline_client([FakeHTTPResponse(200, good_body("x", finish="content_filter"))])
    result = engine_for(client).process_message("Hello")
    assert result["success"] is False
    assert result["reason"] == "content_blocked"
    assert result["retryable"] is False
    assert result["fallback_response"] == ConversationEngine.FALLBACK_GENERIC

    print("Permanent failure passed.")

    # ------------------------------------------
    # TEST 6: Retry limit is respected
    # ------------------------------------------

    print("\n[TEST 6] Retry limit...")

    client = offline_client([FakeHTTPResponse(503)] * 5)
    engine = engine_for(client, attempts=3)
    result = engine.process_message("Hello")
    print(result)
    assert result["success"] is False
    assert result["provider_attempts"] == 3
    assert client.session.posts == 3
    assert result["retryable"] is True
    assert result["fallback_response"] == ConversationEngine.FALLBACK_RETRY_LATER
    # The fallback is never saved as an assistant turn.
    assert all(role == "USER" for role, _ in engine.memory_service.messages)

    print("Retry limit passed.")

    # ------------------------------------------
    # TEST 7: Unexpected exceptions from a client are contained
    # ------------------------------------------

    print("\n[TEST 7] Client exceptions are contained...")

    class ExplodingClient:
        def __init__(self, error):
            self.error = error
            self.calls = 0

        def generate_response(self, messages):
            self.calls += 1
            raise self.error

    exploding = ExplodingClient(KeyError("secret-token-value"))
    result = engine_for(exploding, attempts=3).process_message("Hello")
    print(result)
    assert result["success"] is False
    assert exploding.calls == 1
    assert "secret" not in str(result)

    flaky = ExplodingClient(ConnectionError("network"))
    result = engine_for(flaky, attempts=2).process_message("Hello")
    assert result["success"] is False
    assert flaky.calls == 2
    assert result["retryable"] is True

    print("Exception containment passed.")

    # ------------------------------------------
    # TEST 8: Retry backoff timing
    # ------------------------------------------

    print("\n[TEST 8] Retry backoff...")

    import ai.conversation_engine as engine_module
    sleeps = []
    original_sleep = engine_module.time.sleep
    engine_module.time.sleep = sleeps.append
    try:
        client = offline_client([FakeHTTPResponse(500)] * 3)
        engine = ConversationEngine(
            ai_client=client,
            context_pipeline=FakePipeline(),
            memory_service=FakeMemory(),
            max_provider_attempts=3,
            retry_delay_seconds=0.5,
        )
        engine.initialize()
        engine.process_message("Hello")
    finally:
        engine_module.time.sleep = original_sleep
    print(sleeps)
    assert sleeps == [0.5, 1.0]

    print("Backoff passed.")

    # ------------------------------------------
    # TEST 9: Engine configuration validation and lifecycle
    # ------------------------------------------

    print("\n[TEST 9] Configuration validation and lifecycle...")

    for kwargs in ({"max_provider_attempts": 0}, {"max_provider_attempts": True},
                   {"retry_delay_seconds": -1}):
        try:
            ConversationEngine(ai_client=object(), **kwargs)
            raise AssertionError(f"Accepted invalid config {kwargs}")
        except ValueError:
            pass

    engine = engine_for(offline_client([]))
    engine.shutdown()
    result = engine.process_message("Hello")
    assert result["success"] is False
    assert "not initialized" in result["error"]

    no_client = ConversationEngine(ai_client=None)
    assert no_client.initialize()["success"] is False

    client = offline_client([])
    assert client.shutdown() is True
    assert client.initialized is False
    assert client.generate_response(MESSAGES)["success"] is False

    print("Configuration and lifecycle passed.")

    print("\nALL AI ERROR HANDLING & RECOVERY TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
