"""Publish validated CSVs, their dictionary and the eight-section report."""

import pandas as pd

from common import CFG, ROOT, csv, read, table
from figures import figures

DESCRIPTIONS = {
    "museum": "Institution code, Met or Chicago",
    "object_id": "Institution's catalogue identifier; key together with museum",
    "title": "Museum title, whitespace normalized",
    "date_text": "Museum display date, whitespace normalized",
    "period": "Museum period label, extracted from Chicago display text when identifiable",
    "dynasty_text": "Met's original dynasty wording when supplied",
    "medium": "Museum material description",
    "raw_id": "Source file and zero-based object offset, linked to the change log",
    "raw_file": "Snapshot filename in data/raw/MANIFEST.csv",
    "raw_index": "Zero-based position in Chicago data array, 0 for Met response",
    "start_year": "Inclusive earliest year, negative BCE and positive CE, no year zero",
    "end_year": "Inclusive latest year, negative BCE and positive CE, no year zero",
    "era": "BCE, CE, or BCE–CE for an interval across eras",
    "date_basis": "Display text, display text with API era, API interval or unresolved",
    "uncertain": "True when date text includes a question mark or approximate wording",
    "label_dynasty": "Normalized unambiguous source dynasty, 0 to 31",
    "updated_utc": "Source metadata timestamp, ISO 8601 UTC",
    "dynasty": "Contained dynasty, 0 to 31. Blank for an unresolved assignment",
    "match_rule": "Reason for assignment or absence of a match",
    "material": "One distinct controlled material term from the medium",
    "object_count": "Number of objects in this museum and dynasty group",
}
ROLES = [
    ("Files and profiling", "discovery.py, raw snapshots, MANIFEST.csv, quality and source reports"),
    ("API and integration", "ingestion.py, integration.py, integration report"),
    ("Scraping and text", "scraping.py, text_features.py, text tests"),
    ("Cleaning", "cleaning.py, change log, fuzzy review and rejected rows"),
    ("Dates and transformation", "bce.py, transformation.py, figures.py, date tests and figures"),
    (
        "Validation and publishing",
        "validation.py, publishing.py, common.py, pipeline.py, config, logs, schedule, README and final files",
    ),
]


def row_counts():
    rows = []
    for museum in ["Met", "Chicago"]:
        vals = [
            (read(folder, name).museum == museum).sum()
            for folder, name in [
                ("interim", "raw_objects"),
                ("rejected", "objects"),
                ("final", "objects"),
            ]
        ]
        rows.append([museum, *vals])
    rows.append(
        [
            "Wikipedia reigns",
            len(read("interim", "raw_reigns")),
            len(read("rejected", "wikipedia")),
            len(read("final", "dynasty_reigns")),
        ]
    )
    return table(pd.DataFrame(rows, columns=["Source", "Raw", "Rejected", "Final"]))


def report(data=None, notes=None):
    team, sample = CFG["team"], CFG["sample"]
    role_table = table(
        pd.DataFrame(
            [[name or "Pending", role, files] for name, (role, files) in zip(team["members"], ROLES)],
            columns=["Student", "Role", "Files owned"],
        )
    )
    if data is None:
        selection = (
            "Before collection, fill the team details, instructor parameter, signed year window, "
            "sample size and random seed in config.yaml. Apply the assigned selection rule to the "
            "search filters if it is more specific than the year window."
        )
        figures_text = "The run generates dynasty counts, top ten materials, start years, missingness, before/after start years and merge coverage with findings."
        reconciliation = "Pending collection. The pipeline replaces this section after validation."
    else:
        selection = (
            (
                f"{team['twist']}. "
                if team["twist"]
                else "**Provisional for development and testing. The date window and personal twist await instructor confirmation before final submission.** "
            )
            + f"Include intervals overlapping {abs(sample['start_year'])}–{abs(sample['end_year'])} BCE. Keep full date bounds. "
            f"Draw {sample['per_museum']} IDs per museum without replacement from sorted unique "
            f"search IDs using seed {sample['seed']} and the museum code. Reproduce using the same "
            "Python version and saved pages. The sample and date window are in config.yaml."
        )
        figures_text = "\n".join(
            f"- [{title}](reports/figures/{name}.png) — {note}" for name, title, note in notes
        )
        reconciliation = (
            row_counts() + f"\n\n**{len(data['objects']):,} catalogue objects**. "
            "For each source, raw = rejected + final. Reigns are reference observations, counted once in dynasty_reigns.csv. "
            "Search pages are sampling frames. Material links, grouped counts and uncertain dates are derived views.\n\n"
            "Catalogue columns in order are " + ", ".join(f"\x60{c}\x60" for c in data["objects"]) + "."
        )
    text = f"""# Ancient Egyptian Museum Collections · Project 22

## 1. Question

Which ancient Egyptian objects in the Met and Chicago samples fit the proposed dynasty ranges?  
How do their materials and start years vary by museum and dynasty?

## 2. Sources

- [The Met](https://metmuseum.github.io/) supplies object IDs, signed years and free-text periods and dynasties.
- [Art Institute of Chicago](https://api.artic.edu/docs/) supplies paginated IDs and dates that combine periods, years and uncertainty.
- [List of pharaohs](https://en.wikipedia.org/wiki/List_of_pharaohs) supplies proposed reigns with gaps and conflicting dates. See the [source evaluation](reports/source_evaluation.md).

## 3. How to run

Use Python 3.12 from the project root. Install with \x60python -m pip install -r requirements.txt\x60. No API keys are needed.

**Offline rebuild** — \x60python src/pipeline.py\x60 verifies every raw hash first, then rebuilds all outputs. Run \x60python src/pipeline.py --verify\x60 for a separate hash check. Run \x60python -m unittest discover -s src -p "test_*.py"\x60 for tests.

**Collection** — \x60python src/pipeline.py --download\x60 fills an empty cache or resumes the same selection. \x60python src/pipeline.py --sample10\x60 fetches five objects per museum in an isolated sample cache. The Wikipedia page is reused. Every collection needs the team's public contact in config.yaml.

**Selection** — {selection}

**Defense** — \x60python src/pipeline.py --trace Met ID\x60 shows the raw object, changes and supporting chronology. Replace ID and museum with a catalogue key. Use \x60--stage\x60 with discovery, integration, cleaning, transformation, validation or publishing to rerun one stage on saved inputs. Rebuild fully after changing upstream settings.

## 4. Row counts

{reconciliation}

## 5. Key cleaning decisions

1. Preserve BCE as negative whole years. Ordinary pandas calendar timestamps cannot faithfully represent these historical BCE labels and the calendar has no year zero. Parse modern timestamps with explicit offsets and convert them to UTC.
2. Prefer one clear display interval. Fall back to ordered API bounds for ambiguous text. Log unresolved dates and keep unknown fields blank so missing evidence stays visible.
3. Reject missing or repeated IDs, unusable inverted bounds, intervals outside the window and modern facsimiles dated to their originals. Preserve every rejection and reason.
4. Review titles at similarity ≥ {CFG["thresholds"]["fuzzy"]:.0%} within a museum and start year to catch small spelling changes. Distinct pieces often share titles, so keep different IDs.
5. Normalize Roman, ordinal and numeric labels. Use the longest complete proposal per section to cover uncertain boundaries, falling back to dated reigns. Require full interval containment and use a museum label only to break a tie.
6. Flag question marks and approximate wording, including c. and ca., to preserve uncertainty.
7. Expand distinct recognized materials per object. Retain the original medium for unfamiliar terms and leave missing material links absent.

## 6. Figures

{figures_text}

## 7. Limitations

The Met search is limited to its first 10,000 results. Some dates extend beyond the window. Joint sections for Dynasties 7–10 lack separate boundaries. Broad intervals may cross dynasties, and the [integration report](reports/integration_report.md) identifies disagreements with museum labels. Catalogue counts cannot estimate historical production.

## 8. Team roles

Team number {team["number"] or "pending"}. The six students’ names and semester Git history await confirmation.

{role_table}
"""
    (ROOT / "README.md").write_text(text, encoding="utf8")


def publish(data):
    notes = figures(data)
    reigns = read("interim", "wikipedia")
    refs = {
        "table_no": "One-based wikitable number",
        "row_no": "One-based table body row",
        "label": "Dynasty heading",
        "cells": "Text of the original row excluding citations",
        "raw_id": "Wikipedia table and row key",
        "date_text": "Reign wording from the table",
        "dynasty": "Normalized dynasty of the ruler's section",
    }
    rows = []
    for name, frame in {**data, "dynasty_reigns": reigns}.items():
        csv(frame, "final", name)
        for col in frame:
            desc = refs.get(col) if name == "dynasty_reigns" else None
            kind = (
                "integer"
                if col
                in [
                    "dynasty",
                    "label_dynasty",
                    "start_year",
                    "end_year",
                    "object_count",
                    "raw_index",
                    "table_no",
                    "row_no",
                ]
                else "boolean"
                if col == "uncertain"
                else "string"
            )
            rows.append([name + ".csv", col, kind, frame[col].isna().sum(), desc or DESCRIPTIONS[col]])
    csv(
        pd.DataFrame(rows, columns=["file", "column", "type", "missing_rows", "definition"]),
        "final",
        "data_dictionary",
    )
    report(data, notes)
