import asyncio

import pytest

from daily_reports.clients.audio import AudioError, to_mp3


async def make_ogg() -> bytes:
    process = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-c:a",
        "libopus",
        "-f",
        "ogg",
        "pipe:1",
        stdout=asyncio.subprocess.PIPE,
    )
    stdout, _ = await process.communicate()
    return stdout


async def test_to_mp3_converts_ogg():
    mp3 = await to_mp3(await make_ogg())
    assert mp3[:3] == b"ID3" or mp3[0] == 0xFF
    assert len(mp3) > 1000


async def test_to_mp3_rejects_garbage():
    with pytest.raises(AudioError):
        await to_mp3(b"definitely not audio")


async def test_to_mp3_missing_ffmpeg(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(AudioError):
        await to_mp3(b"x")
