import base64
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

PROVIDER = {"zdr": True, "data_collection": "deny", "require_parameters": True}


class LLMError(Exception):
    pass


def strict_schema(node: Any) -> Any:
    if isinstance(node, dict):
        result = {key: strict_schema(value) for key, value in node.items()}
        if result.get("type") == "object":
            result["additionalProperties"] = False
        return result
    if isinstance(node, list):
        return [strict_schema(item) for item in node]
    return node


class LLMClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        max_tokens: int,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_tokens = max_tokens
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "X-OpenRouter-Title": "daily-reports",
        }
        self.http = http or httpx.AsyncClient(timeout=120)

    async def post(self, path: str, payload: dict) -> dict:
        response = await self.http.post(
            f"{self.base_url}{path}", json=payload, headers=self.headers
        )
        if response.is_error:
            raise LLMError(f"HTTP {response.status_code}: {response.text[:500]}")
        try:
            body = response.json()
        except ValueError as exc:
            raise LLMError("response is not JSON") from exc
        if not isinstance(body, dict):
            raise LLMError("unexpected response body")
        if body.get("error"):
            raise LLMError(f"provider error: {body['error']}")
        return body

    async def complete(
        self, model: str, system: str, user: str, schema: type[T], reasoning: str = ""
    ) -> T:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": self.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": True,
                    "schema": strict_schema(schema.model_json_schema()),
                },
            },
            "provider": PROVIDER,
        }
        if reasoning:
            payload["reasoning"] = {"effort": reasoning}
        body = await self.post("/chat/completions", payload)
        try:
            choice = body["choices"][0]
            content = choice["message"]["content"]
            finish_reason = choice.get("finish_reason")
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("malformed completion response") from exc
        if finish_reason == "length":
            raise LLMError("response cut off by max_tokens")
        if not isinstance(content, str) or not content.strip():
            raise LLMError("empty completion content")
        try:
            return schema.model_validate_json(content)
        except ValidationError as exc:
            raise LLMError(f"invalid completion content: {exc}") from exc

    async def transcribe(self, model: str, audio_mp3: bytes) -> str:
        payload = {
            "model": model,
            "input_audio": {
                "data": base64.b64encode(audio_mp3).decode(),
                "format": "mp3",
            },
            "provider": PROVIDER,
        }
        body = await self.post("/audio/transcriptions", payload)
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise LLMError("empty transcript")
        return text.strip()
