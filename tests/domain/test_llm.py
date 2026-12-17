import base64
import json

import httpx
import pytest
from pydantic import BaseModel

from daily_reports.clients.llm import LLMClient, LLMError

PROVIDER = {"zdr": True, "data_collection": "deny", "require_parameters": True}


class Inner(BaseModel):
    value: int


class Answer(BaseModel):
    ok: bool
    inner: Inner


def make_client(handler) -> tuple[LLMClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapper(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(wrapper))
    return LLMClient("key", "https://example.test/api/v1", 1234, http), seen


def completion(content, finish_reason="stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]},
    )


GOOD = json.dumps({"ok": True, "inner": {"value": 1}})


async def test_complete_payload():
    client, seen = make_client(lambda request: completion(GOOD))
    result = await client.complete("m/x", "sys", "usr", Answer, "high")
    assert result == Answer(ok=True, inner=Inner(value=1))
    request = seen[0]
    assert str(request.url) == "https://example.test/api/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer key"
    assert request.headers["X-OpenRouter-Title"] == "daily-reports"
    payload = json.loads(request.content)
    assert payload["model"] == "m/x"
    assert payload["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "usr"},
    ]
    assert payload["max_tokens"] == 1234
    assert payload["provider"] == PROVIDER
    assert payload["reasoning"] == {"effort": "high"}
    json_schema = payload["response_format"]["json_schema"]
    assert payload["response_format"]["type"] == "json_schema"
    assert json_schema["name"] == "Answer"
    assert json_schema["strict"] is True
    schema = json_schema["schema"]
    assert schema["additionalProperties"] is False
    assert schema["$defs"]["Inner"]["additionalProperties"] is False


async def test_complete_without_reasoning():
    client, seen = make_client(lambda request: completion(GOOD))
    await client.complete("m", "s", "u", Answer)
    assert "reasoning" not in json.loads(seen[0].content)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(401, json={"error": {"message": "bad key"}}),
        httpx.Response(200, json={"error": {"message": "upstream failed"}}),
        httpx.Response(200, text="not json"),
        completion(GOOD, "length"),
        completion(None),
        completion(""),
        completion("not json"),
        completion(json.dumps({"ok": "maybe"})),
        httpx.Response(200, json={"choices": []}),
    ],
)
async def test_complete_errors(response):
    client, _ = make_client(lambda request: response)
    with pytest.raises(LLMError):
        await client.complete("m", "s", "u", Answer)


async def test_transport_error_propagates():
    def handler(request):
        raise httpx.ConnectError("down")

    client, _ = make_client(handler)
    with pytest.raises(httpx.TransportError):
        await client.complete("m", "s", "u", Answer)


async def test_transcribe_payload():
    client, seen = make_client(lambda request: httpx.Response(200, json={"text": " hi \n"}))
    assert await client.transcribe("stt/x", b"mp3data") == "hi"
    request = seen[0]
    assert str(request.url) == "https://example.test/api/v1/audio/transcriptions"
    assert request.headers["Authorization"] == "Bearer key"
    assert json.loads(request.content) == {
        "model": "stt/x",
        "input_audio": {"data": base64.b64encode(b"mp3data").decode(), "format": "mp3"},
        "provider": PROVIDER,
    }


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(502, text="bad gateway"),
        httpx.Response(200, json={"error": {"message": "x"}}),
        httpx.Response(200, json={"text": "  "}),
        httpx.Response(200, json={}),
    ],
)
async def test_transcribe_errors(response):
    client, _ = make_client(lambda request: response)
    with pytest.raises(LLMError):
        await client.transcribe("m", b"x")
