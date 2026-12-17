import re
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from daily_reports.apps.admin.app import app
from daily_reports.domain.models import (
    Employee,
    EmployeeStatus,
    FragmentSource,
    McpToken,
    Pause,
    PauseStatus,
    Reglament,
)
from daily_reports.domain.services import reports, tokens
from daily_reports.domain.services import reglaments as reglament_service

MOMENT = datetime(2026, 3, 4, 12, 0, tzinfo=UTC)


@pytest.fixture
async def http():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost", follow_redirects=False
    ) as client:
        yield client


@pytest.fixture
async def data(session, make_employee, make_reglament):
    reglament = await make_reglament()
    employee = await make_employee(name="Alice")
    session.add(
        Pause(
            employee_id=employee.id,
            date_from=date(2026, 3, 1),
            date_to=date(2026, 3, 2),
            reason="vacation",
            status=PauseStatus.approved,
        )
    )
    report, fragment = await reports.add_fragment(
        session, employee.id, date(2026, 3, 4), FragmentSource.voice, "did stuff", MOMENT
    )
    check = await reports.save_check(session, report, fragment, reglament.id, True, "ok", "Final")
    token, _ = await tokens.issue(session, "claude", MOMENT + timedelta(days=30))
    await session.commit()
    return employee, report, fragment, check, token


VIEWS = ["chat", "employee", "pause", "reglament", "report", "fragment", "check", "mcp-token"]


async def test_index(http):
    assert (await http.get("/admin/")).status_code == 200


@pytest.mark.parametrize("identity", VIEWS)
async def test_list_and_detail(http, data, identity):
    listing = await http.get(f"/admin/{identity}/list")
    assert listing.status_code == 200
    detail = await http.get(f"/admin/{identity}/details/1")
    assert detail.status_code == 200


async def test_read_only_views(http, data):
    for identity in ["report", "fragment", "check"]:
        assert (await http.get(f"/admin/{identity}/create")).status_code == 403
        assert (await http.get(f"/admin/{identity}/edit/1")).status_code == 403


async def test_create_reglament_sets_next_version(http, session, data):
    response = await http.post(
        "/admin/reglament/create",
        data={
            "title": "New",
            "description": "d",
            "prompt": "p",
            "window_start": "16:00",
            "window_end": "22:00",
            "reminder_at": "21:00",
        },
    )
    assert response.status_code == 302
    created = await session.scalar(select(Reglament).where(Reglament.version == 2))
    assert created.title == "New"
    assert created.is_active is False
    assert (await reglament_service.get_current(session)).version == 1


async def test_edit_reglament_keeps_version_and_activate_switches(http, session, data):
    old = await session.scalar(select(Reglament).where(Reglament.version == 1))
    new = await reglament_service.create(session, "Draft", "d", "p")
    await session.commit()
    response = await http.post(
        f"/admin/reglament/edit/{new.id}",
        data={
            "title": "Final",
            "description": "d",
            "prompt": "new prompt",
            "window_start": "09:00",
            "window_end": "23:00",
            "reminder_at": "22:00",
        },
    )
    assert response.status_code == 302
    await session.refresh(new)
    assert (new.title, new.prompt, new.version, new.is_active) == ("Final", "new prompt", 2, False)
    response = await http.get(f"/admin/reglament/action/activate?pks={new.id}")
    assert response.status_code == 302
    await session.refresh(new)
    await session.refresh(old)
    assert (new.is_active, old.is_active) == (True, False)


async def test_create_reglament_form_defaults(http):
    page = await http.get("/admin/reglament/create")
    assert "16:00" in page.text and "22:00" in page.text and "21:00" in page.text


async def test_create_token_shows_plaintext_once(http, session):
    response = await http.post(
        "/admin/mcp-token/create",
        data={"name": "claude", "expires_at": "2027-01-01 00:00:00"},
    )
    assert response.status_code == 200
    row = await session.scalar(select(McpToken))
    assert row.name == "claude"
    plaintext = re.search(r'value="([^"]+)" readonly id="modal-secret-value"', response.text)[1]
    assert tokens.hash_token(plaintext) == row.token_hash
    assert plaintext not in (await http.get("/admin/mcp-token/list")).text
    assert plaintext not in (await http.get(f"/admin/mcp-token/details/{row.id}")).text
    assert row.token_hash not in (await http.get(f"/admin/mcp-token/details/{row.id}")).text


async def test_revoke_token(http, session, data):
    token = data[4]
    response = await http.get(f"/admin/mcp-token/action/revoke?pks={token.id}")
    assert response.status_code == 302
    await session.refresh(token)
    assert token.revoked_at is not None


async def test_edit_employee(http, session, data):
    employee = data[0]
    response = await http.post(
        f"/admin/employee/edit/{employee.id}",
        data={"name": "Alice B", "status": "blocked", "instruction": "", "external_data": "{}"},
    )
    assert response.status_code == 302
    await session.refresh(employee)
    assert employee.name == "Alice B"
    assert employee.status == "blocked"


async def test_activation_in_admin_sets_activated_at_once(http, session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending, name="Bob")
    form = {"name": "Bob", "status": "active", "instruction": "", "external_data": "{}"}
    await http.post(f"/admin/employee/edit/{employee.id}", data=form)
    await session.refresh(employee)
    first = employee.activated_at
    assert first is not None
    await http.post(f"/admin/employee/edit/{employee.id}", data={**form, "status": "blocked"})
    await http.post(f"/admin/employee/edit/{employee.id}", data=form)
    await session.refresh(employee)
    assert employee.activated_at == first


async def test_employee_form_offers_only_active_and_blocked(http, data):
    page = (await http.get(f"/admin/employee/edit/{data[0].id}")).text
    options = re.findall(r'<option[^>]*value="([a-z_]+)"', page)
    assert options == ["active", "blocked"]
    response = await http.post(
        f"/admin/employee/edit/{data[0].id}",
        data={"name": "A", "status": "pending", "instruction": "", "external_data": "{}"},
    )
    assert response.status_code == 400


async def test_history_pages_show_employee_and_wrap_long_text(http, session, data):
    employee, report, fragment, check, _ = data
    wrapped = '<div style="white-space: pre-wrap">'
    for url, text in [
        ("/admin/fragment/list", "did stuff"),
        ("/admin/check/list", "ok"),
        (f"/admin/report/details/{report.id}", "Final"),
    ]:
        page = (await http.get(url)).text
        assert f"{wrapped}{text}</div>" in page
    for url in ["/admin/fragment/list", "/admin/check/list"]:
        assert employee.name in (await http.get(url)).text
    empty = await reports.add_fragment(
        session, employee.id, date(2026, 3, 5), FragmentSource.text, "<b>x</b>", MOMENT
    )
    await session.commit()
    page = (await http.get(f"/admin/report/details/{empty[0].id}")).text
    assert f"{wrapped}</div>" in page
    assert "&lt;b&gt;x&lt;/b&gt;" in (await http.get("/admin/fragment/list")).text


async def test_fragment_voice_has_listen_link(http, session, data, monkeypatch):
    from daily_reports.clients import storage
    from daily_reports.config import settings

    monkeypatch.setattr(settings, "s3_endpoint_url", "http://s3.test")
    monkeypatch.setattr(settings, "s3_region", "us-east-1")
    monkeypatch.setattr(settings, "s3_bucket", "voices")
    monkeypatch.setattr(settings, "s3_access_key_id", "key")
    monkeypatch.setattr(settings, "s3_secret_access_key", "secret")
    storage.client.cache_clear()
    fragment = data[2]
    fragment.audio_key = "reports/voice/1.ogg"
    await session.commit()
    for url in ["/admin/fragment/list", f"/admin/fragment/details/{fragment.id}"]:
        page = (await http.get(url)).text
        assert re.search(
            r'<a href="http://s3\.test/voices/reports/voice/1\.ogg\?[^"]+"[^>]*>Listen</a>', page
        )
    storage.client.cache_clear()


async def test_create_pause_validation(http, session, data):
    employee = data[0]
    base = {"employee": employee.id, "reason": "other", "reason_comment": ""}
    bad_order = await http.post(
        "/admin/pause/create",
        data={**base, "date_from": "2026-03-10", "date_to": "2026-03-09", "status": "approved"},
    )
    no_comment = await http.post(
        "/admin/pause/create",
        data={**base, "date_from": "2026-03-10", "date_to": "2026-03-11", "status": "approved"},
    )
    assert bad_order.status_code == 400
    assert no_comment.status_code == 400
    ok = await http.post(
        "/admin/pause/create",
        data={
            **base,
            "reason": "vacation",
            "date_from": "2026-03-10",
            "date_to": "2026-03-11",
            "status": "approved",
        },
    )
    assert ok.status_code == 302
    assert len((await session.scalars(select(Pause))).all()) == 2
