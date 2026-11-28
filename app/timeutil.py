"""站点时区与时间窗口口径。

站点时区固定为 Asia/Shanghai（无夏令时）。若运行环境缺少时区数据库，
退化为固定 +08:00 偏移，判定结果与窗口边界完全一致。
所有对外输出的时间都是带偏移的 ISO 8601 字符串。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

try:  # pragma: no cover - 分支取决于运行环境是否带时区库
    from zoneinfo import ZoneInfo

    SITE_TZ = ZoneInfo('Asia/Shanghai')
except Exception:  # pragma: no cover
    SITE_TZ = timezone(timedelta(hours=8), 'Asia/Shanghai')

DAY = timedelta(days=1)


def now_site() -> datetime:
    return datetime.now(SITE_TZ)


def as_site(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=SITE_TZ)
    return value.astimezone(SITE_TZ)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return as_site(value).isoformat(timespec='seconds')


def day_start(value: datetime) -> datetime:
    return as_site(value).replace(hour=0, minute=0, second=0, microsecond=0)


def week_start(value: datetime) -> datetime:
    start = day_start(value)
    return start - timedelta(days=start.weekday())


def parse_date(text: str, field_name: str, tool: str = 'my_tasks_lookup') -> datetime:
    """把 YYYY-MM-DD 解析成该日 00:00（站点时区）。"""
    from app.tools.errors import ToolValidationError

    try:
        day: date = date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ToolValidationError(tool, field_name, 'expects YYYY-MM-DD, got ' + repr(text))
    return datetime(day.year, day.month, day.day, tzinfo=SITE_TZ)


def overdue_days(due_at: datetime, now: datetime) -> int:
    """不足一天按一天计，避免出现「逾期 0 天」这种无意义的标记。"""
    hours = (as_site(now) - as_site(due_at)).total_seconds() / 3600.0
    if hours <= 0:
        return 0
    return int(-(-hours // 24))


def overdue_hours(due_at: datetime, now: datetime) -> int:
    hours = (as_site(now) - as_site(due_at)).total_seconds() / 3600.0
    if hours <= 0:
        return 0
    return int(-(-hours // 1))
