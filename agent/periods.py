"""Month handling. Months are 'YYYY-MM' text everywhere."""

import re

FIRST, LAST = "2024-01", "2025-12"
NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
         "September", "October", "November", "December"]
SHORT = [n[:3] for n in NAMES]
ALL_MONTHS = [f"{y}-{m:02d}" for y in (2024, 2025) for m in range(1, 13)]

_NAME = "|".join(NAMES + SHORT + ["Sept"])
PERIOD = re.compile(
    rf"\b(?:(?P<iso>20\d\d-\d\d)|(?P<name>{_NAME})\.?(?: (?P<name_year>20\d\d))?"
    rf"|(?P<q>Q[1-4])(?: (?P<q_year>20\d\d))?|(?P<year>20\d\d))\b")


def between(first: str, last: str) -> set[str]:
    return {m for m in ALL_MONTHS if first <= m <= last}


def label(month: str) -> str:
    return f"{NAMES[int(month[5:]) - 1]} {month[:4]}"


def period_is_covered(match: re.Match, months: set[str]) -> bool:
    """True when a period named in a text overlaps the months that were queried."""
    if match["iso"]:
        return match["iso"] in months
    if match["name"]:
        number = SHORT.index(match["name"][:3]) + 1
        return any(int(m[5:]) == number and match["name_year"] in (None, m[:4]) for m in months)
    if match["q"]:
        quarter = int(match["q"][1])
        return any((int(m[5:]) + 2) // 3 == quarter and match["q_year"] in (None, m[:4])
                   for m in months)
    return any(m[:4] == match["year"] for m in months)
