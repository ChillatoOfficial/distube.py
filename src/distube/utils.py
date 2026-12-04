from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from typing import Any
from urllib.parse import urlparse

from .errors import DisTubeError

SUPPORTED_PROTOCOLS = {"http", "https", "file"}


def format_duration(seconds: float | int | None) -> str:
    """Format seconds as ``mm:ss`` or ``hh:mm:ss`` like DisTube."""

    if not seconds:
        return "00:00"
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return "00:00"
    if not math.isfinite(value) or value <= 0:
        return "00:00"
    total = math.floor(value)
    secs = total % 60
    minutes = (total % 3600) // 60
    hours = total // 3600
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    if minutes > 0:
        return f"{minutes:02d}:{secs:02d}"
    return f"00:{secs:02d}"


def is_url(value: Any) -> bool:
    if not isinstance(value, str) or not value or " " in value:
        return False
    parsed = urlparse(value)
    if parsed.scheme not in SUPPORTED_PROTOCOLS:
        return False
    return bool(parsed.netloc) if parsed.scheme != "file" else bool(parsed.netloc or parsed.path)


def is_object(value: Any) -> bool:
    return isinstance(value, Mapping)


def check_invalid_key(target: Mapping[str, Any], source: Mapping[str, Any] | Collection[str], source_name: str) -> None:
    if not is_object(target):
        raise DisTubeError("INVALID_TYPE", "object", target, source_name)
    valid = set(source.keys() if isinstance(source, Mapping) else source)
    invalid = next((key for key in target if key not in valid), None)
    if invalid is not None:
        raise DisTubeError("INVALID_KEY", source_name, invalid)


def is_member_instance(member: Any) -> bool:
    """Structural member check, avoiding a hard dependency on a Discord library."""

    if member is None:
        return False
    guild = getattr(member, "guild", None)
    member_id = getattr(member, "id", None)
    if member_id is None or getattr(guild, "id", None) is None:
        return False
    user = getattr(member, "user", member)
    user_id = getattr(user, "id", member_id)
    return user_id == member_id


formatDuration = format_duration
isURL = is_url
isObject = is_object
checkInvalidKey = check_invalid_key
isMemberInstance = is_member_instance
