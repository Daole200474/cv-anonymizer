"""Publication timestamps and public recruitment badges."""
from datetime import datetime, timedelta, timezone


def utc_datetime(value: str | None) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value) if value else None
    except (ValueError, TypeError):
        return None
    if parsed is None:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def first_publication_at(previous, opening, status, *, now=None) -> str | None:
    """Freeze a reached publication time; an unstarted schedule may still change."""
    now = now or datetime.now(timezone.utc)
    first = utc_datetime(previous)
    if first and first <= now:
        return previous
    if status != "open":
        return None
    planned = utc_datetime(opening)
    return (planned if planned and planned > now else now).isoformat()


def publication_badges(first_published_at, close_at, *, now=None) -> dict[str, bool]:
    now = now or datetime.now(timezone.utc)
    first, closing = utc_datetime(first_published_at), utc_datetime(close_at)
    is_expiring = bool(closing and timedelta(0) < closing - now <= timedelta(days=7))
    return {
        "is_new": not is_expiring and bool(first and timedelta(0) <= now - first < timedelta(days=7)),
        "is_expiring": is_expiring,
    }
