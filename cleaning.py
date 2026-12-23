"""Retain one audit entry per affected source row and operation."""

import logging
import re
from difflib import SequenceMatcher
from itertools import combinations

import pandas as pd

from bce import era_of, parse_date, uncertain, utc
from common import CFG, csv
from text_features import clean_text, dynasty, materials

logger = logging.getLogger(__name__)


def change(log, key, step, col, rule, before, after):
    log.append(
        {
            "raw_id": key,
            "step": step,
            "column": col,
            "rule": rule,
            "rows_affected": 1,
            "before_example": before,
            "after_example": after,
        }
    )


def reject(row, reason, log):
    change(log, row["raw_id"], "reject", "row", reason, "input", "rejected")
    return {**row, "reject_reason": reason}


def fuzzy(frame, log):
    """Title resemblance is a review signal. Distinct accession IDs survive."""
    review = []
    threshold = CFG["thresholds"]["fuzzy"]
    for (museum, start), group in frame.groupby(["museum", "start_year"], dropna=False):
        for a, b in combinations(group.itertuples(), 2):
            if not a.title or not b.title:
                continue
            ratio = SequenceMatcher(None, a.title.casefold(), b.title.casefold()).ratio()
            if ratio >= threshold:
                if a.accession and b.accession and a.accession != b.accession:
                    reason = f"separate accessions {a.accession} and {b.accession}"
                elif a.medium != b.medium:
                    reason = "different medium descriptions and object IDs"
                elif pd.notna(a.end_year) and pd.notna(b.end_year) and a.end_year != b.end_year:
                    reason = "different end years and object IDs"
                else:
                    reason = "distinct catalogue IDs; shared title cannot establish identity"
                for item, other in ((a, b), (b, a)):
                    change(
                        log,
                        item.raw_id,
                        "title review",
                        "object_id",
                        f"{reason}, compared with {other.object_id}",
                        item.object_id,
                        item.object_id,
                    )
                review.append(
                    [
                        museum,
                        a.object_id,
                        b.object_id,
                        a.title,
                        b.title,
                        round(ratio, 4),
                        "retain both",
                        reason,
                    ]
                )
    csv(
        pd.DataFrame(
            review,
            columns=[
                "museum",
                "id_1",
                "id_2",
                "title_1",
                "title_2",
                "similarity",
                "decision",
                "reason",
            ],
        ),
        "reports",
        "fuzzy_review",
    )


def clean_objects(raw, log):
    seen, good, bad = set(), [], []
    for r in raw.to_dict("records"):
        key = r["raw_id"]
        identity = r["museum"], r["object_id"]
        if not identity[1] or identity in seen:
            bad.append(
                reject(r, "missing object ID" if not identity[1] else "duplicate museum and ID", log)
            )
            continue
        if re.search(
            r"\b(?:facsimile|modern copy|modern reproduction)\b",
            r.get("object_type") or "",
            re.IGNORECASE,
        ):
            bad.append(reject(r, "modern copy of an ancient original", log))
            continue
        for col in ["title", "date_text", "medium", "dynasty_text", "period"]:
            value = clean_text(r[col]) or None
            if r[col] != value:
                change(log, key, "normalize", col, "Unicode NFKC and whitespace", r[col], value)
            r[col] = value
        date = r["date_text"]
        if r["museum"] == "Chicago" and date:
            period = re.match(r"^([^,()]*?\b(?:Kingdom|Period|Era))\b", date, re.IGNORECASE)
            if period:
                r["period"] = period[1]
                change(log, key, "period", "period", "extract leading period label", date, period[1])
        a, b, _ = parse_date(date)
        api = [
            None if pd.isna(x) or not x or int(x) != x else int(x)
            for x in (r["api_start"], r["api_end"])
        ]
        if a is not None:
            method = "display text"
        elif (
            None not in api
            and max(api) < 0
            and re.search(r"\d{3,4}\s*[-–—]\s*\d{3,4}\b", date or "")
            and parse_date(date, "BCE")[0] is not None
        ):
            a, b, _ = parse_date(date, "BCE")
            method = "display text with API era"
        elif None not in api and api[0] <= api[1]:
            a, b = api
            method = "API interval"
        else:
            method = "unresolved"
        if date and not method.startswith("display text"):
            logger.warning("Unparsed or ambiguous date %s %r; %s", key, date, method)
        if method == "unresolved" and None not in api and api[0] > api[1]:
            bad.append(reject(r, "inverted API years with no usable display interval", log))
            continue
        if a is not None and (a > CFG["sample"]["end_year"] or b < CFG["sample"]["start_year"]):
            change(
                log,
                key,
                "date",
                "start_year,end_year,era",
                method,
                f"{date} | {api}",
                f"{a}, {b}, {era_of(a, b)}",
            )
            bad.append(reject(r, "outside selected year window", log))
            continue
        change(
            log,
            key,
            "date",
            "start_year,end_year,era",
            method,
            f"{date} | {api}",
            f"{a}, {b}, {era_of(a, b)}",
        )
        flag = uncertain(date)
        change(log, key, "uncertainty", "uncertain", "approximation or question mark", date, flag)
        label = r["dynasty_text"] or date
        number = dynasty(label)
        change(
            log,
            key,
            "dynasty label",
            "label_dynasty",
            "normalize unambiguous numbered label",
            label,
            number,
        )
        updated = None
        if r["updated"]:
            try:
                updated = utc(r["updated"])
            except ValueError:
                logger.warning("Invalid source timestamp %s %r", key, r["updated"])
            change(
                log,
                key,
                "timestamp",
                "updated_utc",
                "explicit ISO offset to UTC",
                r["updated"],
                updated,
            )
        tags = materials(r["medium"])
        change(
            log,
            key,
            "materials",
            "material",
            "distinct controlled terms from medium",
            r["medium"],
            ", ".join(tags),
        )
        seen.add(identity)
        good.append(
            {
                k: r[k]
                for k in [
                    "museum",
                    "object_id",
                    "accession",
                    "title",
                    "date_text",
                    "period",
                    "dynasty_text",
                    "medium",
                    "raw_id",
                    "raw_file",
                    "raw_index",
                ]
            }
            | {
                "start_year": a,
                "end_year": b,
                "era": era_of(a, b),
                "date_basis": method,
                "uncertain": flag,
                "label_dynasty": number,
                "updated_utc": updated,
            }
        )
    result = pd.DataFrame(good)
    for col in ("start_year", "end_year", "label_dynasty"):
        result[col] = result[col].astype("Int64")
    fuzzy(result, log)
    result = result.drop(columns="accession")
    for museum in ("Met", "Chicago"):
        csv(result[result.museum == museum], "interim", museum.lower())
    rejects = pd.DataFrame(bad, columns=[*raw.columns, "reject_reason"])
    csv(rejects, "rejected", "objects")
    return result, rejects


def clean_reigns(raw, log):
    good, bad = [], []
    for r in raw.to_dict("records"):
        key, date = r["raw_id"], r["date_text"]
        number = dynasty(r["label"])
        change(log, key, "dynasty label", "dynasty", "normalize numbered heading", r["label"], number)
        if number is None:
            bad.append(reject(r, "unnumbered, combined or out-of-scope dynasty", log))
            continue
        # An unqualified duration in years is not a calendar date.
        date = re.sub(r"\(circa\)", "", date, flags=re.IGNORECASE)
        if re.search(r"\bBC\b.*\b(?:after|before|or)\s+\d+\s+BC\b", date, re.IGNORECASE):
            logger.warning("Competing reign dates %s %r", key, date)
            bad.append(reject(r, "conflicting proposed reigns", log))
            continue
        a, b, _ = parse_date(date, "BCE" if re.search(r"\d{3,4}\s*[-–—]\s*\d{3,4}", date) else None)
        if a is None or b >= 0 or a < -6000:
            logger.warning("Unresolved reign %s %r", key, date)
            bad.append(reject(r, "no single usable BCE reign interval", log))
            continue
        change(log, key, "reign years", "start_year,end_year", "signed BCE", date, f"{a}, {b}")
        good.append({**r, "dynasty": number, "start_year": a, "end_year": b})
    if not good:
        raise ValueError("No usable Wikipedia reigns")
    accepted = pd.DataFrame(good)
    rejects = pd.DataFrame(bad, columns=[*raw.columns, "reject_reason"])
    csv(accepted, "interim", "wikipedia")
    csv(rejects, "rejected", "wikipedia")
    return accepted, rejects
