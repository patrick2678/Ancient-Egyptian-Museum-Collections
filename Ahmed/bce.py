"""Historical years have no year zero. Never pass an ancient year to Timestamp."""

import re
import unicodedata
from datetime import UTC, datetime


def utc(text):
    """Parse modern retrieval / API timestamps separately from historical years."""
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            return (
                datetime.strptime(text, fmt)
                .astimezone(UTC)
                .isoformat(timespec="seconds")
                .replace("+00:00", "Z")
            )
        except (ValueError, TypeError):
            pass
    raise ValueError(f"Invalid timestamp: {text}")


ERA = r"(?:BCE?|CE|AD)\b"
YEAR = r"(?<![\d/])(\d{1,6})(?![\d/])"
RANGE = re.compile(
    rf"{YEAR}\s*({ERA})?\s*\??\s*(?:-|to\b|through\b)\s*"
    rf"(?:ca?\.?|about|circa)?\s*({ERA})?\s*{YEAR}\s*({ERA})?",
    re.IGNORECASE,
)
SINGLE = re.compile(rf"{YEAR}\s*({ERA})|({ERA})\s*{YEAR}", re.IGNORECASE)


def normalize(text):
    s = unicodedata.normalize("NFKC", text or "").upper()
    s = re.sub(r"(?<=[BCADE])\.", "", s)
    s = re.sub(r"\bB\s*C\s*E\b", "BCE", s)
    s = re.sub(r"\bB\s*C\b", "BC", s)
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    return re.sub("[‐‑‒–—−]", "-", s)


def signed(year, era):
    if not year or int(year) == 0:
        raise ValueError("Missing year or historical year zero")
    return -int(year) if era.upper().startswith("B") else int(year)


def era_of(start, end):
    if start is None or end is None:
        return None
    return "BCE" if end < 0 else ("CE" if start > 0 else "BCE–CE")


def parse_date(text, default_era=None):
    """Return a single defensible interval, or blanks for ambiguous/partial text."""
    s = normalize(text)
    # Wikipedia adds durations after the calendar interval. A second dash there
    # (e.g. "5–6 years") must not become an independent historical interval.
    s = re.sub(r"\([^()]*(?:YEARS?|MONTHS?|DAYS?)\b[^()]*\)", "", s)
    months = (
        r"(?:JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)"
    )
    s = re.sub(rf"\b(?:\d{{1,2}}\s+)?{months}(?:/{months})?\s*", "", s)
    s = re.sub(r"(?<=\d)\?", "", s)
    s = re.sub(r"\b(?:DYNAST(?:Y|IES)|DYN\.?)\s*\d{1,2}(?:\s*[-/]\s*\d{1,2})?\b", "", s)
    if re.search(r"\b(?:CENTUR(?:Y|IES)|MILLENNIUM|CENT\.|REIGN YEAR)\b|\d\s*/\s*\d", s):
        return None, None, None
    dates = []
    for m in RANGE.finditer(s):
        a, e1, pre, b, e2 = m.groups()
        prefix = re.search(rf"({ERA})\s*$", s[: m.start()])
        e1 = e1 or (prefix[1] if prefix else None)
        if not (e1 or e2 or pre or default_era):
            continue
        # A shorter endpoint may be literal (332–30 BCE). Never invent digits.
        if int(a) and int(b):
            dates.append(
                (signed(a, e1 or e2 or pre or default_era), signed(b, e2 or pre or e1 or default_era))
            )
    if not dates:
        for a, suffix, prefix, b in SINGLE.findall(s):
            if int(a or b):
                year = signed(a or b, suffix or prefix)
                dates.append((year, year))
    if len(dates) != 1 or dates[0][0] > dates[0][1]:
        return None, None, None
    return *dates[0], era_of(*dates[0])


def uncertain(text):
    return bool(
        re.search(
            r"\?|(?<![\w.])ca?\.(?![A-Za-z])|\b(?:circa|about|probably|perhaps|possibly|approx(?:imately)?)\b",
            text or "",
            re.IGNORECASE,
        )
    )
