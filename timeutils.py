"""Timestamp helpers.

Every timestamp the platform stores is normalized to one canonical form:
UTC, ISO 8601, always with microseconds (e.g.
"2026-09-25T10:00:00.000000+00:00"). Because the format is fixed-width,
plain string comparison in SQLite (ORDER BY timestamp) matches
chronological order.
"""

from datetime import datetime, timezone


def parse_timestamp(timestamp):
    """Parse an ISO 8601 string into an aware UTC datetime. Naive timestamps
    are assumed to be UTC. Raises TypeError/ValueError if unparseable."""
    parsed = datetime.fromisoformat(timestamp)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def to_canonical(moment):
    """Format an aware datetime in the canonical stored form."""
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def normalize_timestamp(timestamp):
    """Convert any accepted ISO 8601 string to the canonical stored form."""
    return to_canonical(parse_timestamp(timestamp))


def utc_now_iso():
    return to_canonical(datetime.now(timezone.utc))
