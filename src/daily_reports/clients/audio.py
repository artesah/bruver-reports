class AudioError(Exception):
    pass


async def to_mp3(data: bytes) -> bytes:
    raise NotImplementedError
