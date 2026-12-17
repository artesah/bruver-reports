import asyncio


class AudioError(Exception):
    pass


async def to_mp3(data: bytes) -> bytes:
    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "mp3",
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise AudioError("ffmpeg is not installed") from exc
    stdout, stderr = await process.communicate(data)
    if process.returncode != 0:
        raise AudioError(f"ffmpeg failed: {stderr.decode(errors='replace')[:500]}")
    if not stdout:
        raise AudioError("ffmpeg produced no output")
    return stdout
