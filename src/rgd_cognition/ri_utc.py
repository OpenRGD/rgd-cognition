"""Opt-in RI receipt label grammar for synthetic C1 consumers."""
from datetime import datetime
from enum import Enum
import re


class UtcProfile(Enum):
    """Selected by the trusted fixture host, never by an observation."""
    RI_V1 = "ri-utc-v1"


_LABEL = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})"
    r"(?:\.\d{1,9})?(?:Z|\+00:00)", re.ASCII,
)


def valid_ri_label(value):
    """Check the calendar and whole second. Never convert or rewrite the fraction."""
    if type(value) is not str or len(value) > 35:
        return False
    match = _LABEL.fullmatch(value)
    if match is None:
        return False
    try:
        datetime(*(int(component) for component in match.groups()))
    except ValueError:
        return False
    return True
