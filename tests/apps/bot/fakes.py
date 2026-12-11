from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock


class FakeBot:
    def __init__(self, fail_for: set[int] | None = None):
        self.sent = []
        self.fail_for = fail_for or set()

    async def send_message(self, chat_id, text, **kwargs):
        if chat_id in self.fail_for:
            raise RuntimeError("blocked")
        self.sent.append((chat_id, text, kwargs))


class FakeGraph:
    def __init__(self, result):
        self.result = result

    async def ainvoke(self, state):
        return self.result


def make_message(
    chat_id=1,
    text=None,
    voice=None,
    date=datetime(2026, 1, 12, 16, 0, tzinfo=UTC),
    username="user",
    full_name="Test User",
):
    return SimpleNamespace(
        text=text,
        voice=voice,
        date=date,
        chat=SimpleNamespace(id=chat_id),
        from_user=SimpleNamespace(id=chat_id, username=username, full_name=full_name),
        answer=AsyncMock(),
        react=AsyncMock(),
    )


def make_callback(user_id):
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id),
        message=SimpleNamespace(edit_text=AsyncMock(), edit_reply_markup=AsyncMock()),
        answer=AsyncMock(),
    )
