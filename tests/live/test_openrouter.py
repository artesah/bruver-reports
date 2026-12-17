import asyncio
import shutil

import pytest

from daily_reports.clients.audio import to_mp3
from daily_reports.clients.llm import LLMClient
from daily_reports.config import settings
from daily_reports.domain.graph.nodes import (
    CHECK_PROMPT,
    COMPOSE_PROMPT,
    FILTER_PROMPT,
    CheckResult,
    ComposeResult,
    FilterResult,
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not settings.openrouter_api_key, reason="OPENROUTER_API_KEY is empty"),
]

REPORT = (
    "<reglament>\nList what was done today.\n</reglament>\n\n"
    "<instruction>\nnone\n</instruction>\n\n"
    "<earlier_messages>\n[10:00] Fixed the login bug\n</earlier_messages>\n\n"
    "<new_message>\nReviewed two pull requests\n</new_message>"
)


@pytest.fixture
async def client():
    llm = LLMClient(
        settings.openrouter_api_key, settings.openrouter_base_url, settings.llm_max_tokens
    )
    yield llm
    await llm.http.aclose()


async def test_filter(client):
    result = await client.complete(
        settings.model_filter,
        FILTER_PROMPT,
        "<message>\nFixed the login bug\n</message>",
        FilterResult,
        settings.reasoning_filter,
    )
    assert result.relevant is True


async def test_check(client):
    result = await client.complete(
        settings.model_check,
        CHECK_PROMPT,
        REPORT,
        CheckResult,
        settings.reasoning_check,
    )
    assert result.reason


async def test_compose(client):
    result = await client.complete(
        settings.model_compose,
        COMPOSE_PROMPT,
        REPORT,
        ComposeResult,
        settings.reasoning_compose,
    )
    assert result.content


@pytest.mark.skipif(shutil.which("say") is None, reason="macOS say is missing")
async def test_transcribe(client, tmp_path):
    aiff = tmp_path / "clip.aiff"
    ogg = tmp_path / "clip.ogg"
    sentence = "Today I fixed the login bug and reviewed two pull requests"
    for command in (
        ["say", "-o", str(aiff), sentence],
        ["ffmpeg", "-loglevel", "error", "-i", str(aiff), "-c:a", "libopus", str(ogg)],
    ):
        process = await asyncio.create_subprocess_exec(*command)
        assert await process.wait() == 0
    mp3 = await to_mp3(ogg.read_bytes())
    text = await client.transcribe(settings.model_transcribe, mp3)
    assert "login" in text.lower()
