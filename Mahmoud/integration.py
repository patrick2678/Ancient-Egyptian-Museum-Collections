"""Stack museum catalogues, then make a conservative interval assignment."""

import pandas as pd

from cleaning import change
from common import csv, md, read, table


def stack_sources():
    """Combine the two source schemas before deduplication; preserve every raw key."""
    frames = [read("interim", "raw_" + name) for name in ("met", "chicago")]
    if not frames[0].columns.equals(frames[1].columns):
        raise ValueError("Catalogue column mismatch")
    stacked = pd.concat(frames, ignore_index=True)
    if len(stacked) != sum(map(len, frames)) or stacked.raw_id.duplicated().any():
        raise ValueError("Every raw observation must have a distinct file and offset")
    csv(stacked, "interim", "raw_objects")


def choose(start, end, label, ranges):
    if pd.isna(start) or pd.isna(end):
        return None, "undated", []
    hits = [int(d.dynasty) for d in ranges.itertuples() if d.start_year <= start <= end <= d.end_year]
    if len(hits) == 1:
        return hits[0], "contained", hits
    if len(hits) > 1 and pd.notna(label) and label in hits:
        return int(label), "label breaks tie", hits
    return None, "overlap" if hits else "no containment", hits


def integrate(objects, reigns, log):
    stacked = objects.copy()
    raw = read("interim", "raw_objects")
    if stacked.duplicated(["museum", "object_id"]).any():
        raise ValueError("Stack requires unique (museum, object_id)")
    sections = read("interim", "section_proposals")
    for s in sections.itertuples():
        change(
            log,
            s.raw_id,
            "section proposal",
            "start_year,end_year",
            "longest fully specified proposed interval in this section",
            s.date_text,
            f"{s.start_year}, {s.end_year}",
        )
    evidence = pd.concat(
        [sections, reigns.loc[~reigns.label.isin(sections.label), sections.columns]], ignore_index=True
    )
    ranges = evidence.groupby("dynasty", as_index=False).agg(
        start_year=("start_year", "min"), end_year=("end_year", "max"), evidence=("raw_id", "|".join)
    )
    csv(ranges, "interim", "dynasty_ranges")
    assigned, reasons = [], []
    for row in stacked.itertuples():
        d, why, hits = choose(row.start_year, row.end_year, row.label_dynasty, ranges)
        change(
            log, row.raw_id, "range match", "dynasty", why, str(hits), str(d) if d is not None else ""
        )
        assigned.append(d)
        reasons.append(why)
    stacked["dynasty"] = pd.array(assigned, dtype="Int64")
    stacked["match_rule"] = reasons
    right = ranges.rename(columns={"start_year": "range_start", "end_year": "range_end"})
    joined = stacked.merge(right, on="dynasty", how="outer", indicator=True, validate="many_to_one")
    counts = joined["_merge"].value_counts().reindex(["both", "left_only", "right_only"], fill_value=0)
    counts.index = ["Matched objects", "Museum only", "Dynasty only"]
    csv(counts.rename_axis("status").reset_index(name="rows"), "interim", "merge_counts")
    result = joined.loc[joined._merge != "right_only", stacked.columns].copy()
    result = result.sort_values(["museum", "object_id"]).reset_index(drop=True)
    if len(result) != len(stacked):
        raise ValueError("An object was duplicated or lost")
    csv(result, "interim", "integrated")
    conflicts = result.loc[
        (result.dynasty != result.label_dynasty).fillna(False),
        ["museum", "object_id", "date_text", "label_dynasty", "dynasty"],
    ]
    md(
        "integration_report",
        f"""# Integration report

## Catalogue stack

Met ({raw.museum.eq("Met").sum()}) + Chicago ({raw.museum.eq("Chicago").sum()}) = {len(raw)} raw observations. The vertical union preserves a unique source file and offset for each record. After cleaning, {len(stacked)} keys are unique on (museum, object_id). Cross-museum identity is never inferred.

## Reign intervals

The reference includes {len(reigns)} usable reign observations. In {len(sections)} sections, Wikipedia also gives [proposed dates](../data/interim/section_proposals.csv). The longest fully specified proposal in each such section takes precedence over individual reigns to avoid shrinking the dynasty to its few dated rulers. Equal durations use document order. Other sections use the earliest and latest usable reign years. Grouping sections yields {len(ranges)} [unique dynasty ranges](../data/interim/dynasty_ranges.csv). Evidence keys identify the one-based table and body row or the paragraph number prefixed with p.

A candidate must contain the full closed object interval. Only a matching museum label can break a tie. Missing or ambiguous cases stay unmatched. The choice of chronology can change assignments.

## Main merge

The full outer join validates many objects to one range on dynasty. Inputs have {len(stacked)} and {len(right)} rows. It yields {len(joined)} rows, including unmatched reference ranges. All reference observations remain in the reign table. The catalogue contains {len(result)} objects.

{table(counts.rename_axis("Status").reset_index(name="Rows"))}

{table(result.match_rule.value_counts().rename_axis("Assignment").reset_index(name="Objects"))}

## Differences from the museum label

{len(conflicts)} assigned records have a different normalized source label. Both values are retained. The range match is a chronological inference, not a revision of the museum record. Combined sections for Dynasties 7–8 and 9–10 do not supply individual boundaries.

{table(conflicts)}""",
    )
    return result, counts
