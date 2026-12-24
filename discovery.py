"""Unpack source-specific fields and profile saved observations."""

import pandas as pd

from common import P, csv, md, table
from scraping import proposals

PROFILE = [
    "museum",
    "object_id",
    "title",
    "date_text",
    "start_year",
    "end_year",
    "dynasty",
    "period",
    "medium",
    "updated_utc",
    "raw_id",
    "raw_file",
    "raw_index",
]


def unpack(wiki, records):
    results = []
    for museum, file, index, obj in records:
        met = museum == "Met"
        oid = obj.get("objectID" if met else "id")
        results.append(
            {
                "museum": museum,
                "object_id": str(oid) if oid else None,
                "title": obj.get("title"),
                "object_type": obj.get("objectName") if met else None,
                "accession": obj.get("accessionNumber") if met else None,
                "date_text": obj.get("objectDate" if met else "date_display"),
                "api_start": obj.get("objectBeginDate" if met else "date_start"),
                "api_end": obj.get("objectEndDate" if met else "date_end"),
                "dynasty_text": obj.get("dynasty") if met else None,
                "period": obj.get("period") if met else None,
                "medium": obj.get("medium" if met else "medium_display"),
                "updated": obj.get("metadataDate" if met else "updated_at"),
                "raw_file": file,
                "raw_index": index,
                "raw_id": f"{file}#{index}",
            }
        )
    objects = pd.DataFrame(results).replace(r"^\s*$", None, regex=True)
    reigns = pd.DataFrame(wiki[1]).assign(raw_file=wiki[0])
    metadata = pd.DataFrame(
        proposals((P["raw"] / wiki[0]).read_bytes(), wiki[0]),
        columns=["raw_id", "label", "raw_file", "date_text", "dynasty", "start_year", "end_year"],
    )
    csv(metadata, "interim", "section_proposals")
    for source in ("Met", "Chicago"):
        csv(objects[objects.museum == source], "interim", "raw_" + source.lower())
    csv(reigns, "interim", "raw_reigns")
    return objects, reigns


def before(raw):
    return raw.rename(
        columns={
            "api_start": "start_year",
            "api_end": "end_year",
            "updated": "updated_utc",
            "dynasty_text": "dynasty",
        }
    )[PROFILE]


def profile(raw, reigns, clean, rejected, pools):
    reviews = pd.read_csv(P["reports"] / "fuzzy_review.csv")
    parts = [
        "# Data quality report",
        "Blank strings count as missing. Ranges are inclusive signed years.",
        (
            f"Title review retained both catalogue IDs in {len(reviews)} candidate pairs. "
            "See [pair evidence and decisions](fuzzy_review.csv)."
        ),
    ]
    for source, frame in [*raw.groupby("museum"), ("Wikipedia", reigns)]:
        keys = ["object_id"] if source != "Wikipedia" else ["table_no", "row_no"]
        dups = frame.duplicated(keys).sum()
        parts.extend([f"## {source}", f"{len(frame)} raw rows, {dups} duplicate keys."])
        rows = []
        for col in frame:
            values = frame[col].mask(frame[col].astype("string").str.strip().eq(""))
            limits = ""
            if col in ("api_start", "api_end", "table_no", "row_no"):
                limits = f"{values.min()} … {values.max()}"
            rows.append(
                [
                    col,
                    int(values.isna().sum()),
                    round(values.isna().mean() * 100, 2),
                    values.nunique(),
                    limits,
                ]
            )
        parts.append(
            table(pd.DataFrame(rows, columns=["Column", "Missing", "Missing %", "Distinct", "Range"]))
        )
    comparison = (
        pd.DataFrame({"Before": before(raw).isna().mean(), "After": clean[PROFILE].isna().mean()}) * 100
    )
    csv(comparison.rename_axis("column").reset_index(), "interim", "missingness")
    parts += [
        "## Comparable catalogue fields",
        (
            "The source dynasty label is compared with the assigned dynasty. "
            "Year bounds use the numeric API fields before cleaning. Fields created only during processing "
            "are profiled separately below."
        ),
        table(comparison.round(2).rename_axis("Field").reset_index()),
        table(
            (clean.isna().mean() * 100)
            .round(2)
            .rename_axis("Published column")
            .reset_index(name="Missing %")
        ),
        (
            f"Clean start years span {clean.start_year.min()} to {clean.start_year.max()}. "
            f"Clean end years span {clean.end_year.min()} to {clean.end_year.max()}. "
            f"{len(rejected)} rejected source rows are preserved."
        ),
        "![Missingness](figures/04_missing.png)",
        "![Start years](figures/05_before_after.png)",
    ]
    md("data_quality_report", "\n\n".join(parts))
    md(
        "source_evaluation",
        f"""# Source evaluation

## [The Metropolitan Museum of Art](https://metmuseum.github.io/)

The collecting institution supplies stable object identifiers and curatorial descriptions. Search returns IDs, with details in separate JSON records. Negative years, abbreviations, blank fields and broad periods require interpretation. Search versions and rankings change. The saved v1.1 search uses department 10 and Egypt, up to the API's 10,000-result window ({pools["Met"]:,} unique candidates).

## [Art Institute of Chicago](https://api.artic.edu/docs/)

Museum catalogue records have stable numeric IDs. The API returns readable JSON but combines dynasty names, uncertainty and dates in prose. Numeric bounds sometimes differ from the display text. Search by Egypt as place of origin yielded {pools["Chicago"]:,} unique candidates. Follow next_url where present and use current_page and total_pages where omitted. Changing metadata or pagination can change results.

## [Wikipedia contributors, List of pharaohs](https://en.wikipedia.org/wiki/List_of_pharaohs)

This public secondary compilation cites competing chronologies. Headings and reign tables are readable, but row spans, combined houses, missing dates, alternate reigns and overlapping ranges limit precision. Page structure and proposed dates can change. The cached HTML, table and row numbers preserve the evidence. Derived chronology is attributed to the linked contributors under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Search IDs and robots rules are collection metadata. Object bodies and dynasty-table observations are the input rows. The manifest counts table rows with a reign or date column. Section proposals are context from the same page and remain linked by paragraph number. Retrieval times and URLs are in the [manifest](../data/raw/MANIFEST.csv).""",
    )
