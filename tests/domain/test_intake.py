from datetime import date, datetime, timezone
from typing import Any

import pytest
from sqlalchemy import func, select

from daily_reports.domain.models import Check, FragmentSource
from daily_reports.domain.services import employees, reports
from daily_reports.domain.services.intake import Outcome, process_message

INSIDE = datetime(2026, 1, 5, 15, 0, tzinfo=timezone.utc)
LATER = datetime(2026, 1, 5, 16, 0, tzinfo=timezone.utc)
OUTSIDE = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
DAY = date(2026, 1, 5)


class FakeGraph:
    def __init__(self, result: dict[str, Any] | None = None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.states: list[dict[str, Any]] = []

    async def ainvoke(self, state):
        self.states.append(state)
        if self.error:
            raise self.error
        return self.result


def accepted(text="clean text"):
    return {
        "relevant": True,
        "text": text,
        "accepted": True,
        "reason": "good",
        "content": "final report",
        "check_failed": False,
    }


def rejected():
    return {
        "relevant": True,
        "text": "partial",
        "accepted": False,
        "reason": "add details",
        "content": None,
        "check_failed": False,
    }


async def run(
    session,
    graph,
    employee,
    text="hello",
    received_at=INSIDE,
    source=FragmentSource.text,
    load_audio=None,
):
    loaded = await employees.get_by_telegram_chat_id(session, employee.chat.telegram_chat_id)
    return await process_message(session, graph, loaded, source, text, load_audio, received_at)


async def count_checks(session):
    return await session.scalar(select(func.count()).select_from(Check))


async def test_no_reglament(session, make_employee):
    employee = await make_employee()
    graph = FakeGraph(accepted())
    result = await run(session, graph, employee)
    assert result.outcome == Outcome.no_reglament
    assert graph.states == []


@pytest.mark.parametrize(
    "moment",
    [
        OUTSIDE,
        datetime(2026, 1, 5, 13, 59, tzinfo=timezone.utc),
        datetime(2026, 1, 5, 20, 0, tzinfo=timezone.utc),
    ],
)
async def test_outside_window(session, make_employee, make_reglament, moment):
    employee = await make_employee()
    reglament = await make_reglament()
    graph = FakeGraph(accepted())
    result = await run(session, graph, employee, received_at=moment)
    assert result.outcome == Outcome.outside_window
    assert result.reglament.id == reglament.id
    assert graph.states == []


async def test_accepted(session, make_employee, make_reglament):
    employee = await make_employee(instruction="be strict")
    reglament = await make_reglament(prompt="the prompt")
    graph = FakeGraph(accepted())
    result = await run(session, graph, employee)
    assert result.outcome == Outcome.accepted
    assert result.reason == "good"
    state = graph.states[0]
    assert state["kind"] == "text"
    assert state["text"] == "hello"
    assert state["audio"] is None
    assert state["language"] == "en"
    assert state["reglament_prompt"] == "the prompt"
    assert state["instruction"] == "be strict"
    assert state["fragments"] == []
    assert state["already_submitted"] is False
    assert state["check_failed"] is False
    report = await reports.get_day_report(session, employee.id, DAY)
    assert report.submitted is True
    assert report.content == "final report"
    assert [f.text for f in report.fragments] == ["clean text"]
    assert report.fragments[0].created_at == INSIDE
    assert report.fragments[0].checks[0].reglament_id == reglament.id


async def test_rejected_then_earlier_fragments_passed(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    first = FakeGraph(rejected())
    assert (await run(session, first, employee)).outcome == Outcome.rejected
    second = FakeGraph(accepted())
    result = await run(session, second, employee, text="more", received_at=LATER)
    assert result.outcome == Outcome.accepted
    fragments = second.states[0]["fragments"]
    assert [f["text"] for f in fragments] == ["partial"]
    assert fragments[0]["created_at"] == INSIDE
    assert second.states[0]["already_submitted"] is False
    report = await reports.get_day_report(session, employee.id, DAY)
    assert report.submitted is True
    assert len(report.fragments) == 2


async def test_rejected_stores_reason(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    result = await run(session, FakeGraph(rejected()), employee)
    assert result.outcome == Outcome.rejected
    assert result.reason == "add details"
    report = await reports.get_day_report(session, employee.id, DAY)
    assert report.submitted is False
    assert report.fragments[0].checks[0].accepted is False


async def test_saved_after_submit(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    await run(session, FakeGraph(accepted()), employee)
    graph = FakeGraph(accepted("addition"))
    result = await run(session, graph, employee, text="extra", received_at=LATER)
    assert result.outcome == Outcome.saved_after_submit
    assert graph.states[0]["already_submitted"] is True
    assert [f["text"] for f in graph.states[0]["fragments"]] == ["clean text"]
    report = await reports.get_day_report(session, employee.id, DAY)
    assert [f.text for f in report.fragments] == ["clean text", "addition"]
    assert report.content == "final report"
    assert await count_checks(session) == 1


async def test_check_failed_keeps_fragment_without_check(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    graph = FakeGraph({"relevant": True, "text": "kept", "check_failed": True})
    result = await run(session, graph, employee)
    assert result.outcome == Outcome.check_failed
    report = await reports.get_day_report(session, employee.id, DAY)
    assert [f.text for f in report.fragments] == ["kept"]
    assert report.submitted is False
    assert await count_checks(session) == 0


async def test_irrelevant_stores_nothing(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    result = await run(session, FakeGraph({"relevant": False}), employee)
    assert result.outcome == Outcome.irrelevant
    assert await reports.get_day_report(session, employee.id, DAY) is None


async def test_graph_error_returns_retry(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    result = await run(session, FakeGraph(error=RuntimeError("boom")), employee)
    assert result.outcome == Outcome.retry
    assert await reports.get_day_report(session, employee.id, DAY) is None


async def test_voice_loads_audio(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    graph = FakeGraph(accepted())

    async def load_audio():
        return b"bytes"

    result = await run(
        session, graph, employee, text=None, source=FragmentSource.voice, load_audio=load_audio
    )
    assert result.outcome == Outcome.accepted
    assert graph.states[0]["kind"] == "voice"
    assert graph.states[0]["audio"] == b"bytes"
    assert graph.states[0]["text"] is None


async def test_load_audio_error_returns_retry(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    graph = FakeGraph(accepted())

    async def load_audio():
        raise OSError("download failed")

    result = await run(
        session, graph, employee, text=None, source=FragmentSource.voice, load_audio=load_audio
    )
    assert result.outcome == Outcome.retry
    assert graph.states == []


@pytest.fixture
def uploads(monkeypatch):
    from daily_reports.clients import storage
    from daily_reports.config import settings

    calls = []

    async def upload(key, data, content_type):
        calls.append((key, data, content_type))

    monkeypatch.setattr(settings, "s3_bucket", "bucket")
    monkeypatch.setattr(settings, "s3_prefix", "reports/")
    monkeypatch.setattr(storage, "upload", upload)
    return calls


async def run_voice(session, graph, employee):
    async def load_audio():
        return b"ogg"

    return await run(
        session, graph, employee, text=None, source=FragmentSource.voice, load_audio=load_audio
    )


async def stored_fragment(session, employee):
    report = await reports.get_day_report(session, employee.id, DAY)
    return report.fragments[-1] if report else None


async def test_voice_is_stored_and_linked(session, make_employee, make_reglament, uploads):
    employee = await make_employee()
    await make_reglament()
    result = await run_voice(session, FakeGraph(accepted()), employee)
    assert result.outcome == Outcome.accepted
    fragment = await stored_fragment(session, employee)
    key = f"reports/voice/{DAY.isoformat()}/{employee.id}/{fragment.id}.ogg"
    assert uploads == [(key, b"ogg", "audio/ogg")]
    assert fragment.audio_key == key


async def test_voice_upload_failure_keeps_report(
    session, make_employee, make_reglament, uploads, monkeypatch
):
    from daily_reports.clients import storage

    async def broken(key, data, content_type):
        raise OSError("s3 down")

    monkeypatch.setattr(storage, "upload", broken)
    employee = await make_employee()
    await make_reglament()
    result = await run_voice(session, FakeGraph(accepted()), employee)
    assert result.outcome == Outcome.accepted
    fragment = await stored_fragment(session, employee)
    assert fragment.audio_key is None
    assert await count_checks(session) == 1


async def test_irrelevant_voice_and_text_are_not_uploaded(
    session, make_employee, make_reglament, uploads
):
    employee = await make_employee()
    await make_reglament()
    await run_voice(session, FakeGraph({"relevant": False, "text": "hi"}), employee)
    await run(session, FakeGraph(accepted()), employee)
    assert uploads == []


async def test_voice_not_uploaded_without_bucket(
    session, make_employee, make_reglament, uploads, monkeypatch
):
    from daily_reports.config import settings

    monkeypatch.setattr(settings, "s3_bucket", "")
    employee = await make_employee()
    await make_reglament()
    await run_voice(session, FakeGraph(accepted()), employee)
    assert uploads == []
    assert (await stored_fragment(session, employee)).audio_key is None
