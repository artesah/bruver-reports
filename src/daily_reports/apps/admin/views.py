from datetime import UTC, datetime, time

from markupsafe import Markup
from sqladmin import ModelView, action
from sqladmin.secret import Secret
from starlette.requests import Request
from starlette.responses import RedirectResponse
from wtforms import SelectField

from daily_reports.clients import storage
from daily_reports.clients.db import session_factory
from daily_reports.domain.models import (
    Chat,
    Check,
    Employee,
    EmployeeStatus,
    Fragment,
    McpToken,
    Pause,
    PauseReason,
    PauseStatus,
    Reglament,
    Report,
)
from daily_reports.domain.services import reglaments, tokens


class ChatAdmin(ModelView, model=Chat):
    can_create = False
    can_edit = False
    column_list = [Chat.id, Chat.full_name, Chat.username, Chat.telegram_chat_id, Chat.created_at]
    column_default_sort = [("created_at", True)]


class EmployeeAdmin(ModelView, model=Employee):
    can_create = False
    can_delete = False
    column_list = [
        Employee.name,
        Employee.status,
        Employee.chat,
        Employee.activated_at,
        Employee.created_at,
    ]
    column_default_sort = [("created_at", True)]
    form_columns = [Employee.name, Employee.status, Employee.instruction, Employee.external_data]
    form_overrides = {"status": SelectField}
    form_args = {
        "status": {
            "choices": [(s.value, s.value) for s in (EmployeeStatus.active, EmployeeStatus.blocked)]
        }
    }

    async def on_model_change(self, data, model, is_created, request):
        if data.get("status") == EmployeeStatus.active and model.activated_at is None:
            model.activated_at = datetime.now(UTC)


class PauseAdmin(ModelView, model=Pause):
    column_list = [
        Pause.id,
        Pause.employee,
        Pause.date_from,
        Pause.date_to,
        Pause.reason,
        Pause.status,
    ]
    column_default_sort = [("date_from", True)]
    form_columns = [
        Pause.employee,
        Pause.date_from,
        Pause.date_to,
        Pause.reason,
        Pause.reason_comment,
        Pause.status,
    ]
    form_args = {"status": {"default": PauseStatus.approved}}

    async def on_model_change(self, data: dict, model: Pause, is_created: bool, request: Request):
        if data["date_from"] > data["date_to"]:
            raise ValueError("date_from must not be after date_to")
        reason = PauseReason(data["reason"])
        if reason == PauseReason.other and not data.get("reason_comment"):
            raise ValueError("A comment is required for the reason 'other'")


class ReglamentAdmin(ModelView, model=Reglament):
    can_delete = False
    column_list = [
        Reglament.version,
        Reglament.is_active,
        Reglament.title,
        Reglament.window_start,
        Reglament.window_end,
        Reglament.reminder_at,
        Reglament.created_at,
    ]
    column_default_sort = [("version", True)]
    form_columns = [
        Reglament.title,
        Reglament.description,
        Reglament.prompt,
        Reglament.window_start,
        Reglament.window_end,
        Reglament.reminder_at,
    ]
    form_args = {
        "window_start": {"default": time(16, 0)},
        "window_end": {"default": time(22, 0)},
        "reminder_at": {"default": time(21, 0)},
    }

    async def on_model_change(
        self, data: dict, model: Reglament, is_created: bool, request: Request
    ):
        if is_created:
            async with session_factory() as session:
                model.version = await reglaments.next_version(session)

    @action(
        name="activate",
        label="Activate",
        confirmation_message="Make this reglament the active one?",
    )
    async def activate(self, request: Request):
        pks = [pk for pk in request.query_params.get("pks", "").split(",") if pk]
        if len(pks) == 1:
            async with session_factory() as session:
                await reglaments.activate(session, int(pks[0]))
                await session.commit()
        return RedirectResponse(request.url_for("admin:list", identity=self.identity), 302)


def paragraph(model, attribute):
    return Markup('<div style="white-space: pre-wrap">{}</div>').format(
        getattr(model, attribute) or ""
    )


def listen(model, attribute):
    if not model.audio_key:
        return ""
    return Markup('<a href="{}" target="_blank" rel="noopener">Listen</a>').format(
        storage.link(model.audio_key)
    )


class ReportAdmin(ModelView, model=Report):
    can_create = False
    can_edit = False
    can_delete = False
    column_list = [
        Report.id,
        Report.employee,
        Report.date,
        Report.submitted,
        Report.created_at,
        Report.updated_at,
    ]
    column_default_sort = [("date", True)]
    column_formatters_detail = {Report.content: paragraph}


class FragmentAdmin(ModelView, model=Fragment):
    can_create = False
    can_edit = False
    can_delete = False
    column_list = [
        Fragment.id,
        "report.employee",
        "report.date",
        Fragment.source,
        Fragment.audio_key,
        Fragment.text,
        Fragment.created_at,
    ]
    column_labels = {"report.employee": "Employee", "report.date": "Date", "audio_key": "Voice"}
    column_default_sort = [("created_at", True)]
    column_formatters = {Fragment.text: paragraph, Fragment.audio_key: listen}
    column_formatters_detail = {Fragment.text: paragraph, Fragment.audio_key: listen}


class CheckAdmin(ModelView, model=Check):
    can_create = False
    can_edit = False
    can_delete = False
    column_list = [
        Check.id,
        "fragment.report.employee",
        "fragment.report.date",
        Check.accepted,
        Check.reason,
        Check.reglament,
        Check.created_at,
    ]
    column_labels = {"fragment.report.employee": "Employee", "fragment.report.date": "Date"}
    column_default_sort = [("created_at", True)]
    column_formatters = {Check.reason: paragraph}
    column_formatters_detail = {Check.reason: paragraph}


class McpTokenAdmin(ModelView, model=McpToken):
    name_plural = "MCP tokens"
    can_edit = False
    can_delete = False
    column_list = [
        McpToken.id,
        McpToken.name,
        McpToken.created_at,
        McpToken.expires_at,
        McpToken.revoked_at,
        McpToken.last_used_at,
    ]
    column_details_list = column_list
    column_default_sort = [("created_at", True)]
    form_columns = [McpToken.name, McpToken.expires_at]

    async def on_model_change(
        self, data: dict, model: McpToken, is_created: bool, request: Request
    ):
        plaintext, model.token_hash = tokens.generate()
        request.state.token_plaintext = plaintext

    async def after_model_change(
        self, data: dict, model: McpToken, is_created: bool, request: Request
    ):
        Secret.reveal_once(
            request, request.state.token_plaintext, title="MCP token", label="Copy this token now."
        )

    @action(
        name="revoke",
        label="Revoke",
        confirmation_message="Revoke the selected tokens?",
    )
    async def revoke(self, request: Request):
        async with session_factory() as session:
            for pk in request.query_params.get("pks", "").split(","):
                if pk:
                    await tokens.revoke(session, int(pk), datetime.now(UTC))
            await session.commit()
        return RedirectResponse(request.url_for("admin:list", identity=self.identity), 302)


VIEWS = [
    ChatAdmin,
    EmployeeAdmin,
    PauseAdmin,
    ReglamentAdmin,
    ReportAdmin,
    FragmentAdmin,
    CheckAdmin,
    McpTokenAdmin,
]
