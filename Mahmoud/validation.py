"""Fail before publishing if any acceptance check fails."""

import json
import logging
from collections import Counter

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from bce import era_of, uncertain
from common import CFG, P, md, read, table
from ingestion import Cache, chicago_pool, draw, met_pool, verify
from text_features import materials
from transformation import KEY

logger = logging.getLogger(__name__)


def validate(data):
    obj, links, counts, flags = [
        data[k] for k in ("objects", "object_material", "objects_by_dynasty_museum", "uncertain_dates")
    ]
    checks = []

    def check(name, failures):
        n = int(failures)
        checks.append([name, n == 0, n])

    check("Start year does not exceed end year", (obj.start_year > obj.end_year).sum())
    check(
        "Both interval endpoints present or both missing",
        (obj.start_year.isna() ^ obj.end_year.isna()).sum(),
    )
    check("No year zero", (obj.start_year.eq(0) | obj.end_year.eq(0)).sum())
    check("Whole signed calendar years", ((obj.start_year % 1 != 0) | (obj.end_year % 1 != 0)).sum())
    check(
        "Era follows signed endpoints",
        sum(
            r.era != era_of(r.start_year, r.end_year)
            for r in obj.dropna(subset=["start_year", "end_year"]).itertuples()
        ),
    )
    t = CFG["thresholds"]
    for col in ["dynasty", "label_dynasty"]:
        check(
            f"{col} 0 through 31 or empty",
            (~obj[col].dropna().between(max(0, t["dynasty_min"]), min(31, t["dynasty_max"]))).sum(),
        )
    check("Unique museum and object ID", obj.duplicated(KEY).sum())
    check("Identifiers present", obj[KEY].isna().any(axis=1).sum())
    check("Both museums represented", len(set(obj.museum) ^ {"Met", "Chicago"}))
    params = CFG["sample"]
    raw_objects = read("interim", "raw_objects")
    check("Requested total sample", abs(len(raw_objects) - params["size"]))
    offline = Cache(P["raw"], False)
    for museum, pool in [("Met", met_pool), ("Chicago", chicago_pool)]:
        ids = draw(pool(offline), params["per_museum"], museum)
        actual = raw_objects.loc[raw_objects.museum == museum, "object_id"]
        check(
            museum + " sampled IDs reproduce from saved search pages",
            len(set(map(str, ids)) ^ set(actual)) + actual.duplicated().sum(),
        )
    check(
        "Dated objects overlap the configured window",
        ((obj.start_year > params["end_year"]) | (obj.end_year < params["start_year"])).sum(),
    )
    check(
        "UTC metadata format",
        (~obj.updated_utc.dropna().str.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")).sum(),
    )
    check("One observation per material per object", links.duplicated().sum())

    def keys(frame):
        return set(frame[KEY].itertuples(index=False, name=None))

    check("Material links reference catalogue keys", len(keys(links) - keys(obj)))
    expected = {
        (r.museum, r.object_id, t)
        for r in obj.itertuples()
        for t in materials(r.medium if pd.notna(r.medium) else "")
    }
    check(
        "Material vocabulary applied completely",
        len(expected ^ set(links.itertuples(index=False, name=None))),
    )
    marks = obj.date_text.fillna("").map(uncertain)
    check("Uncertainty markers captured", (obj.uncertain != marks).sum())
    check(
        "Uncertain list exactly matches objects",
        len(keys(obj[marks]) ^ keys(flags)) + flags.duplicated(KEY).sum(),
    )
    check("Dynasty and museum totals", abs(int(counts.object_count.sum()) - len(obj)))

    def group_key(row):
        return row.museum, None if pd.isna(row.dynasty) else int(row.dynasty)

    actual_counts = Counter(group_key(r) for r in obj.itertuples())
    published_counts = {group_key(r): r.object_count for r in counts.itertuples()}
    check(
        "Every group count agrees with individual objects",
        sum(
            actual_counts[k] != published_counts.get(k)
            for k in actual_counts.keys() | published_counts.keys()
        )
        + counts.duplicated(["museum", "dynasty"]).sum(),
    )
    ranges = read("interim", "dynasty_ranges").set_index("dynasty")
    failures = 0
    for r in obj.dropna(subset=["dynasty"]).itertuples():
        if (
            r.dynasty not in ranges.index
            or pd.isna(r.start_year)
            or pd.isna(r.end_year)
            or not ranges.at[r.dynasty, "start_year"]
            <= r.start_year
            <= r.end_year
            <= ranges.at[r.dynasty, "end_year"]
        ):
            failures += 1
    check("Assigned intervals contained", failures)
    check("Unique reference dynasty", ranges.index.duplicated().sum())
    evidence = pd.concat([read("interim", "wikipedia"), read("interim", "section_proposals")])
    check(
        "Reference years ordered and BCE",
        ((evidence.start_year > evidence.end_year) | (evidence.end_year >= 0)).sum(),
    )
    check(
        "Chronology evidence exists",
        sum(len(set(e.split("|")) - set(evidence.raw_id)) for e in ranges.evidence),
    )
    for source, raw, kept, rejected in [
        ("Museums", read("interim", "raw_objects"), obj, read("rejected", "objects")),
        (
            "Wikipedia",
            read("interim", "raw_reigns"),
            read("interim", "wikipedia"),
            read("rejected", "wikipedia"),
        ),
    ]:
        accounted = pd.concat([kept.raw_id, rejected.raw_id])
        check(
            source + " raw IDs reconcile",
            len(set(raw.raw_id) ^ set(accounted))
            + accounted.duplicated().sum()
            + raw.raw_id.duplicated().sum(),
        )
        check(source + " rejects explained", rejected.reject_reason.isna().sum())
    audit = read("reports", "cleaning_changelog")
    check("Every object has audit evidence", len(set(obj.raw_id) - set(audit.raw_id)))
    manifest = verify(P["raw"])
    check("Traceable to verified raw files", (~obj.raw_file.isin(manifest)).sum())
    wrong = 0
    for filename, group in obj.groupby("raw_file"):
        source = json.loads((P["raw"] / filename).read_bytes())
        for r in group.itertuples():
            raw_id = source["objectID"] if r.museum == "Met" else source["data"][r.raw_index]["id"]
            wrong += str(raw_id) != r.object_id or r.raw_id != f"{filename}#{r.raw_index}"
    check("Raw object ID and offset agree with catalogue", wrong)
    # Check exported text for truncation or illegal control characters on spreadsheet import.
    unsafe = 0
    for frame in [*data.values(), read("interim", "wikipedia")]:
        strings = frame.select_dtypes(include=["object", "string"])
        unsafe += sum(
            any(
                isinstance(value, str)
                and (len(value) > 32767 or ILLEGAL_CHARACTERS_RE.search(value) is not None)
                for value in row
            )
            for row in strings.itertuples(index=False, name=None)
        )
    check("Published text fits spreadsheet cells", unsafe)
    df = pd.DataFrame(checks, columns=["name", "passed", "failing_rows"])
    md("validation_report", "# Validation report\n\n" + table(df))
    logger.info("%d/%d validation checks passed", df.passed.sum(), len(df))
    if not df.passed.all():
        raise ValueError("Validation failed. See reports/validation_report.md")
