from datetime import date, datetime, time
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class EmployeeStatus(StrEnum):
    pending = "pending"
    active = "active"
    blocked = "blocked"


class PauseReason(StrEnum):
    sick_leave = "sick_leave"
    vacation = "vacation"
    other = "other"


class PauseStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class FragmentSource(StrEnum):
    text = "text"
    voice = "voice"


class Base(DeclarativeBase):
    type_annotation_map = {
        int: BigInteger,
        str: Text,
        datetime: DateTime(timezone=True),
        date: Date,
        time: Time,
        dict[str, Any]: JSONB,
    }


def created_at_column() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_chat_id: Mapped[int] = mapped_column(unique=True)
    username: Mapped[str | None]
    full_name: Mapped[str]
    language: Mapped[str] = mapped_column(default="en", server_default="en")
    created_at: Mapped[datetime] = created_at_column()

    employee: Mapped["Employee | None"] = relationship(back_populates="chat", passive_deletes=True)

    def __str__(self) -> str:
        return f"{self.full_name} ({self.telegram_chat_id})"


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), unique=True)
    name: Mapped[str]
    status: Mapped[EmployeeStatus] = mapped_column(
        Enum(EmployeeStatus, name="employee_status"),
        default=EmployeeStatus.pending,
        server_default=EmployeeStatus.pending.value,
    )
    instruction: Mapped[str | None]
    external_data: Mapped[dict[str, Any] | None]
    activated_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    chat: Mapped[Chat] = relationship(back_populates="employee")

    def __str__(self) -> str:
        return self.name


class Pause(Base):
    __tablename__ = "pauses"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    date_from: Mapped[date]
    date_to: Mapped[date]
    reason: Mapped[PauseReason] = mapped_column(Enum(PauseReason, name="pause_reason"))
    reason_comment: Mapped[str | None]
    status: Mapped[PauseStatus] = mapped_column(
        Enum(PauseStatus, name="pause_status"), default=PauseStatus.pending
    )
    created_at: Mapped[datetime] = created_at_column()

    employee: Mapped[Employee] = relationship()

    def __str__(self) -> str:
        return f"{self.date_from} – {self.date_to}"


class Reglament(Base):
    __tablename__ = "reglaments"
    __table_args__ = (
        Index(
            "uq_reglaments_one_active",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(unique=True)
    title: Mapped[str]
    description: Mapped[str]
    prompt: Mapped[str]
    window_start: Mapped[time] = mapped_column(default=time(16, 0))
    window_end: Mapped[time] = mapped_column(default=time(22, 0))
    reminder_at: Mapped[time] = mapped_column(default=time(21, 0))
    is_active: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = created_at_column()

    def __str__(self) -> str:
        return f"v{self.version} {self.title}"


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("employee_id", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    date: Mapped[date]
    submitted: Mapped[bool] = mapped_column(default=False, server_default="false")
    content: Mapped[str | None]
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    employee: Mapped[Employee] = relationship()
    fragments: Mapped[list["Fragment"]] = relationship(
        back_populates="report", order_by="Fragment.created_at", passive_deletes=True
    )

    def __str__(self) -> str:
        return f"{self.date} #{self.employee_id}"


class Fragment(Base):
    __tablename__ = "fragments"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"))
    source: Mapped[FragmentSource] = mapped_column(Enum(FragmentSource, name="fragment_source"))
    text: Mapped[str]
    audio_key: Mapped[str | None]
    created_at: Mapped[datetime] = created_at_column()

    report: Mapped[Report] = relationship(back_populates="fragments")
    checks: Mapped[list["Check"]] = relationship(
        back_populates="fragment", order_by="Check.created_at", passive_deletes=True
    )

    def __str__(self) -> str:
        return f"#{self.id} {self.created_at:%Y-%m-%d %H:%M}"


class Check(Base):
    __tablename__ = "checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    fragment_id: Mapped[int] = mapped_column(ForeignKey("fragments.id", ondelete="CASCADE"))
    reglament_id: Mapped[int] = mapped_column(ForeignKey("reglaments.id", ondelete="CASCADE"))
    accepted: Mapped[bool]
    reason: Mapped[str]
    created_at: Mapped[datetime] = created_at_column()

    fragment: Mapped[Fragment] = relationship(back_populates="checks")
    reglament: Mapped[Reglament] = relationship()


class McpToken(Base):
    __tablename__ = "mcp_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = created_at_column()
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    last_used_at: Mapped[datetime | None]

    def __str__(self) -> str:
        return self.name
