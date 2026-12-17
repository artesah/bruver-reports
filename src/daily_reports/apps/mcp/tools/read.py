from datetime import UTC, date, datetime

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy import select

from daily_reports.clients.db import session_factory
from daily_reports.domain.models import Reglament
from daily_reports.domain.services import reglaments, statuses
from daily_reports.domain.services.statuses import EmployeeDay

MAX_RANGE_DAYS = 366
READ_ONLY = ToolAnnotations(read_only_hint=True)


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError(f"Invalid date '{value}', expected YYYY-MM-DD") from None


def _iso(moment: datetime) -> str:
    return moment.isoformat()


async def _serialize(session, items: list[EmployeeDay]) -> list[dict]:
    reports = [i.report for i in items if i.report is not None]
    reglament_ids = {c.reglament_id for r in reports for f in r.fragments for c in f.checks}
    versions = {}
    if reglament_ids:
        rows = await session.execute(
            select(Reglament.id, Reglament.version).where(Reglament.id.in_(reglament_ids))
        )
        versions = dict(rows.all())
    return [
        {
            "id": item.employee.id,
            "name": item.employee.name,
            "username": item.employee.chat.username,
            "external_data": item.employee.external_data,
            "status": item.status.value if item.status else None,
            "content": item.report.content if item.report else None,
            "fragments": [
                {
                    "created_at": _iso(f.created_at),
                    "source": f.source.value,
                    "text": f.text,
                    "checks": [
                        {
                            "created_at": _iso(c.created_at),
                            "accepted": c.accepted,
                            "reason": c.reason,
                            "reglament_version": versions[c.reglament_id],
                        }
                        for c in f.checks
                    ],
                }
                for f in (item.report.fragments if item.report else [])
            ],
        }
        for item in items
    ]


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        annotations=READ_ONLY,
        description=(
            "Read-only. Daily work reports of one department's employees for one date "
            "(YYYY-MM-DD). Returns every active employee with the day status "
            "(submitted, not_submitted, paused, weekend or null), the final report content, "
            "and the raw fragments with their reglament checks."
        ),
    )
    async def get_day(date: str) -> list[dict]:
        day = _parse_date(date)
        async with session_factory() as session:
            items = await statuses.get_day(session, day, datetime.now(UTC))
            return await _serialize(session, items)

    @mcp.tool(
        annotations=READ_ONLY,
        description=(
            "Read-only. Daily report status matrix of one department's employees for a date "
            "range (YYYY-MM-DD, inclusive, at most 366 days). Returns every active employee "
            "with a status per date: submitted, not_submitted, paused, weekend or null."
        ),
    )
    async def get_statuses(date_from: str, date_to: str) -> dict:
        start, end = _parse_date(date_from), _parse_date(date_to)
        if start > end:
            raise ToolError("date_from must not be after date_to")
        if (end - start).days + 1 > MAX_RANGE_DAYS:
            raise ToolError(f"Range is too long, the maximum is {MAX_RANGE_DAYS} days")
        async with session_factory() as session:
            rows = await statuses.get_statuses(session, start, end, datetime.now(UTC))
        return {
            "employees": [
                {
                    "id": row.employee.id,
                    "name": row.employee.name,
                    "external_data": row.employee.external_data,
                    "days": {d.isoformat(): s.value if s else None for d, s in row.days.items()},
                }
                for row in rows
            ]
        }

    @mcp.tool(
        annotations=READ_ONLY,
        description=(
            "Read-only. The daily work report of one employee of the department for one date "
            "(YYYY-MM-DD): status, final content, and raw fragments with reglament checks. "
            "Fails if the employee is not found or not active."
        ),
    )
    async def get_report(employee_id: int, date: str) -> dict:
        day = _parse_date(date)
        async with session_factory() as session:
            item = await statuses.get_employee_day(session, employee_id, day, datetime.now(UTC))
            if item is None:
                raise ToolError(f"Active employee {employee_id} not found")
            return (await _serialize(session, [item]))[0]

    @mcp.tool(
        annotations=READ_ONLY,
        description=(
            "Read-only. The current reglament of daily work reports: the rules employees "
            "follow when reporting, with the reporting window and reminder time. "
            "Returns null if no reglament is active."
        ),
    )
    async def get_reglament() -> dict | None:
        async with session_factory() as session:
            current = await reglaments.get_current(session)
        if current is None:
            return None
        return {
            "version": current.version,
            "title": current.title,
            "description": current.description,
            "prompt": current.prompt,
            "window_start": current.window_start.isoformat(),
            "window_end": current.window_end.isoformat(),
            "reminder_at": current.reminder_at.isoformat(),
            "created_at": _iso(current.created_at),
        }
