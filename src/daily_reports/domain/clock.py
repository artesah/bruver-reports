from datetime import date, datetime

from daily_reports.config import settings


def to_local(moment: datetime) -> datetime:
    return moment.astimezone(settings.tz)


def local_date(moment: datetime) -> date:
    return to_local(moment).date()


def is_weekend(day: date) -> bool:
    return day.weekday() in settings.weekend_days
