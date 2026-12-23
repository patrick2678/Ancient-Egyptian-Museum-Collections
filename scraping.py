"""Read dynasty sections in the saved List of pharaohs page."""

import re

from bs4 import BeautifulSoup

from bce import parse_date
from text_features import clean_text, dynasty


def proposals(html, filename):
    """Section metadata supplement the table rows where reigns only give durations."""
    soup = BeautifulSoup(html, "lxml", from_encoding="utf-8")
    for tag in soup.select("sup, .mw-editsection, .sortkey"):
        tag.decompose()
    for i, p in enumerate(soup.select("p"), 1):
        value = clean_text(p.get_text(" ", strip=True))
        if not re.match(r"^Proposed dates\s*:", value, re.IGNORECASE):
            continue
        heading = p.find_previous(["h2", "h3", "h4"])
        label = clean_text(heading.get_text(" ", strip=True))
        number = dynasty(label)
        if number is None:
            continue
        # Preserve competing proposals. Slash alternatives are not point estimates.
        candidates = []
        for match in re.finditer(r"(?<![\d/])\d{3,4}\s*[–—-]\s*\d{3,4}(?![\d/])", value):
            a, b, _ = parse_date(match[0], "BCE")
            if a is not None:
                candidates.append((a, b))
        if candidates:
            a, b = max(candidates, key=lambda pair: pair[1] - pair[0])
            yield {
                "raw_id": f"wiki:p:{i}",
                "label": label,
                "raw_file": filename,
                "date_text": value,
                "dynasty": number,
                "start_year": a,
                "end_year": b,
            }


def extract(html):
    soup = BeautifulSoup(html, "lxml", from_encoding="utf-8")
    for tag in soup.select("sup, .mw-editsection, .sortkey, .mw-collapsible-toggle"):
        tag.decompose()
    rows = []
    for number, tbl in enumerate(soup.select("table.wikitable"), 1):
        heading = tbl.find_previous(["h2", "h3", "h4"])
        if not heading:
            continue
        label = clean_text(heading.get_text(" ", strip=True))
        if not re.search(r"\bdynast(?:y|ies)\b", label, re.IGNORECASE):
            continue
        trs = [r for r in tbl.find_all("tr") if r.find_parent("table") is tbl]
        if not trs:
            continue
        header = [
            clean_text(c.get_text(" ", strip=True))
            for c in trs[0].find_all(["th", "td"], recursive=False)
        ]
        positions = [
            j
            for j, t in enumerate(header)
            if re.match(r"^(?:reign|dates?|years?)(?:\b|s)", t, re.IGNORECASE)
        ]
        if not positions:
            continue
        idx = positions[0]
        for i, tr in enumerate(trs[1:], 1):
            cells = [
                clean_text(c.get_text(" ", strip=True))
                for c in tr.find_all(["th", "td"], recursive=False)
            ]
            if not tr.find("td", recursive=False):
                continue
            # Row spans often suppress the first cell. Count from the right.
            value = cells[idx - len(header)] if len(cells) >= len(header) - idx else ""
            rows.append(
                {
                    "raw_id": f"wiki:{number}:{i}",
                    "table_no": number,
                    "row_no": i,
                    "label": label,
                    "date_text": value,
                    "cells": " | ".join(cells),
                }
            )
    if not rows:
        raise ValueError("No dynasty rows. Inspect Wikipedia table headers.")
    return rows
