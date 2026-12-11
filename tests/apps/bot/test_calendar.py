from datetime import date

from daily_reports.apps.bot.calendar import (
    CalendarCb,
    month_allowed,
    month_keyboard,
    picked_day,
    shift_month,
)


def buttons(markup):
    return [b for row in markup.inline_keyboard for b in row]


def test_days_before_minimum_are_disabled():
    markup = month_keyboard(2026, 1, date(2026, 1, 15))
    days = [CalendarCb.unpack(b.callback_data) for b in buttons(markup)]
    enabled = sorted(d.day for d in days if d.action == "day")
    assert enabled == list(range(15, 32))


def test_prev_disabled_in_minimum_month_and_enabled_after():
    first = month_keyboard(2026, 1, date(2026, 1, 15)).inline_keyboard[0][0]
    assert CalendarCb.unpack(first.callback_data).action == "noop"
    second = month_keyboard(2026, 2, date(2026, 1, 15)).inline_keyboard[0][0]
    data = CalendarCb.unpack(second.callback_data)
    assert (data.action, data.year, data.month) == ("nav", 2026, 1)


def test_callback_data_round_trip():
    data = CalendarCb(action="day", year=2026, month=1, day=20)
    assert CalendarCb.unpack(data.pack()) == data


def test_next_month_wraps_year():
    assert shift_month(2026, 12, 1) == (2027, 1)
    assert shift_month(2026, 1, -1) == (2025, 12)
    assert month_allowed(2027, 1, date(2026, 12, 5))
    assert not month_allowed(2026, 11, date(2026, 12, 5))


def test_picked_day_validation():
    minimum = date(2026, 1, 15)
    assert picked_day(CalendarCb(action="day", year=2026, month=1, day=15), minimum) == minimum
    assert picked_day(CalendarCb(action="day", year=2026, month=1, day=14), minimum) is None
    assert picked_day(CalendarCb(action="day", year=2026, month=2, day=30), minimum) is None
