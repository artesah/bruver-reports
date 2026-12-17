from datetime import UTC, date, datetime, timedelta

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from daily_reports.apps.mcp.server import mcp
from daily_reports.domain.models import (
    EmployeeStatus,
    FragmentSource,
    Pause,
    PauseReason,
    PauseStatus,
)
from daily_reports.domain.services import reports

DAY = date(2026, 3, 4)
MOMENT = datetime(2026, 3, 4, 12, 0, tzinfo=UTC)


@pytest.fixture
async def client():
    async with Client(mcp) as c:
        yield c


async def call(client, name, **args):
    return (await client.call_tool(name, args)).data


@pytest.fixture
async def setup(session, make_employee, make_reglament):
    reglament = await make_reglament()
    active = await make_employee(name="Alice", external_data={"team": "a"})
    paused = await make_employee(name="Bob")
    active.activated_at = paused.activated_at = datetime(2026, 1, 1, tzinfo=UTC)
    await make_employee(status=EmployeeStatus.pending, name="Pending")
    await make_employee(status=EmployeeStatus.blocked, name="Blocked")
    session.add(
        Pause(
            employee_id=paused.id,
            date_from=DAY,
            date_to=DAY,
            reason=PauseReason.vacation,
            status=PauseStatus.approved,
        )
    )
    report, fragment = await reports.add_fragment(
        session, active.id, DAY, FragmentSource.text, "did stuff", MOMENT
    )
    await reports.save_check(session, report, fragment, reglament.id, True, "ok", "Final text")
    await session.commit()
    return active, paused


async def test_get_day(client, setup):
    active, paused = setup
    items = await call(client, "get_day", date="2026-03-04")
    assert [i["name"] for i in items] == ["Alice", "Bob"]
    alice, bob = items
    assert alice["status"] == "submitted"
    assert alice["content"] == "Final text"
    assert alice["external_data"] == {"team": "a"}
    assert alice["username"].startswith("user")
    fragment = alice["fragments"][0]
    assert fragment["source"] == "text"
    assert fragment["text"] == "did stuff"
    assert fragment["created_at"].endswith("+00:00")
    check = fragment["checks"][0]
    assert check["accepted"] is True
    assert check["reglament_version"] == 1
    assert bob["status"] == "paused"
    assert bob["fragments"] == []
    assert bob["content"] is None


async def test_get_day_invalid_date(client):
    with pytest.raises(ToolError):
        await call(client, "get_day", date="nope")


async def test_get_report(client, setup):
    active, paused = setup
    item = await call(client, "get_report", employee_id=active.id, date="2026-03-04")
    assert item["name"] == "Alice"
    assert item["fragments"][0]["checks"][0]["reglament_version"] == 1


async def test_get_report_not_active(client, session, make_employee):
    pending = await make_employee(status=EmployeeStatus.pending)
    with pytest.raises(ToolError):
        await call(client, "get_report", employee_id=pending.id, date="2026-03-04")
    with pytest.raises(ToolError):
        await call(client, "get_report", employee_id=99999, date="2026-03-04")


async def test_get_statuses(client, setup):
    result = await call(client, "get_statuses", date_from="2026-03-03", date_to="2026-03-05")
    alice, bob = result["employees"]
    assert alice["name"] == "Alice"
    assert set(alice["days"]) == {"2026-03-03", "2026-03-04", "2026-03-05"}
    assert alice["days"]["2026-03-04"] == "submitted"
    assert bob["days"]["2026-03-04"] == "paused"
    assert "fragments" not in alice


async def test_get_statuses_validation(client):
    with pytest.raises(ToolError):
        await call(client, "get_statuses", date_from="2026-03-05", date_to="2026-03-04")
    far = (DAY + timedelta(days=400)).isoformat()
    with pytest.raises(ToolError):
        await call(client, "get_statuses", date_from="2026-03-04", date_to=far)


async def test_get_reglament(client, make_reglament):
    assert await call(client, "get_reglament") is None
    await make_reglament()
    await make_reglament(prompt="second")
    result = await call(client, "get_reglament")
    assert result["version"] == 2
    assert result["prompt"] == "second"
    assert result["window_start"] == "16:00:00"


async def test_tools_are_read_only(client):
    tools = await client.list_tools()
    assert sorted(t.name for t in tools) == [
        "get_day",
        "get_reglament",
        "get_report",
        "get_statuses",
    ]
    assert all(t.annotations.read_only_hint for t in tools)
