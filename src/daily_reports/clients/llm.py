from typing import TypeVar

import httpx
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        max_tokens: int,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        raise NotImplementedError

    async def complete(
        self, model: str, system: str, user: str, schema: type[T], reasoning: str = ""
    ) -> T:
        raise NotImplementedError

    async def transcribe(self, model: str, audio_mp3: bytes) -> str:
        raise NotImplementedError
