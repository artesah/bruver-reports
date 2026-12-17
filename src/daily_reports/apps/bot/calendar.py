from calendar import monthcalendar
from datetime import date

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from daily_reports.apps.bot.texts import t


class CalendarCb(CallbackData, prefix="cal"):
    action: str
    year: int
    month: int
    day: int = 0


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + month - 1 + delta
    return index // 12, index % 12 + 1


def month_allowed(year: int, month: int, minimum: date) -> bool:
    return (year, month) >= (minimum.year, minimum.month)


def picked_day(data: CalendarCb, minimum: date) -> date | None:
    try:
        picked = date(data.year, data.month, data.day)
    except ValueError:
        return None
    return picked if picked >= minimum else None


def _button(text: str, action: str, year: int, month: int, day: int = 0) -> InlineKeyboardButton:
    data = CalendarCb(action=action, year=year, month=month, day=day)
    return InlineKeyboardButton(text=text, callback_data=data.pack())


def month_keyboard(
    year: int, month: int, minimum: date, language: str = "en"
) -> InlineKeyboardMarkup:
    prev_year, prev_month = shift_month(year, month, -1)
    next_year, next_month = shift_month(year, month, 1)
    if month_allowed(prev_year, prev_month, minimum):
        prev_button = _button("<", "nav", prev_year, prev_month)
    else:
        prev_button = _button(" ", "noop", year, month)
    rows = [
        [
            prev_button,
            _button(date(year, month, 1).strftime("%B %Y"), "noop", year, month),
            _button(">", "nav", next_year, next_month),
        ],
        [_button(name, "noop", year, month) for name in t("calendar_weekdays", language).split()],
    ]
    for week in monthcalendar(year, month):
        row = []
        for day in week:
            if day == 0:
                row.append(_button(" ", "noop", year, month))
            elif date(year, month, day) < minimum:
                row.append(_button("·", "noop", year, month))
            else:
                row.append(_button(str(day), "day", year, month, day))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)
