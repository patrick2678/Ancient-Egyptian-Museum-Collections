# Data quality report

Blank strings count as missing. Ranges are inclusive signed years.

Title review retained both catalogue IDs in 240 candidate pairs. See [pair evidence and decisions](fuzzy_review.csv).

## Chicago

200 raw rows, 0 duplicate keys.

| Column | Missing | Missing % | Distinct | Range |
| --- | --- | --- | --- | --- |
| museum | 0 | 0.0 | 1 |  |
| object_id | 0 | 0.0 | 200 |  |
| title | 0 | 0.0 | 151 |  |
| object_type | 200 | 100.0 | 0 |  |
| accession | 200 | 100.0 | 0 |  |
| date_text | 0 | 0.0 | 107 |  |
| api_start | 0 | 0.0 | 42 | -3500 … -305 |
| api_end | 0 | 0.0 | 41 | -3000 … 400 |
| dynasty_text | 200 | 100.0 | 0 |  |
| period | 200 | 100.0 | 0 |  |
| medium | 0 | 0.0 | 39 |  |
| updated | 0 | 0.0 | 2 |  |
| raw_file | 0 | 0.0 | 2 |  |
| raw_index | 0 | 0.0 | 100 |  |
| raw_id | 0 | 0.0 | 200 |  |

## Met

200 raw rows, 0 duplicate keys.

| Column | Missing | Missing % | Distinct | Range |
| --- | --- | --- | --- | --- |
| museum | 0 | 0.0 | 1 |  |
| object_id | 0 | 0.0 | 200 |  |
| title | 0 | 0.0 | 141 |  |
| object_type | 1 | 0.5 | 147 |  |
| accession | 0 | 0.0 | 200 |  |
| date_text | 0 | 0.0 | 68 |  |
| api_start | 0 | 0.0 | 47 | -2960 … -300 |
| api_end | 0 | 0.0 | 50 | -2649 … -300 |
| dynasty_text | 18 | 9.0 | 42 |  |
| period | 0 | 0.0 | 29 |  |
| medium | 0 | 0.0 | 81 |  |
| updated | 0 | 0.0 | 24 |  |
| raw_file | 0 | 0.0 | 200 |  |
| raw_index | 0 | 0.0 | 1 |  |
| raw_id | 0 | 0.0 | 200 |  |

## Wikipedia

372 raw rows, 0 duplicate keys.

| Column | Missing | Missing % | Distinct | Range |
| --- | --- | --- | --- | --- |
| raw_id | 0 | 0.0 | 372 |  |
| table_no | 0 | 0.0 | 37 | 4 … 64 |
| row_no | 0 | 0.0 | 59 | 1 … 60 |
| label | 0 | 0.0 | 30 |  |
| date_text | 2 | 0.54 | 267 |  |
| cells | 0 | 0.0 | 372 |  |
| raw_file | 0 | 0.0 | 1 |  |

## Comparable catalogue fields

The source dynasty label is compared with the assigned dynasty. Year bounds use the numeric API fields before cleaning. Fields created only during processing are profiled separately below.

| Field | Before | After |
| --- | --- | --- |
| museum | 0.0 | 0.0 |
| object_id | 0.0 | 0.0 |
| title | 0.0 | 0.0 |
| date_text | 0.0 | 0.0 |
| start_year | 0.0 | 0.0 |
| end_year | 0.0 | 0.0 |
| dynasty | 54.5 | 62.69 |
| period | 50.0 | 1.27 |
| medium | 0.0 | 0.0 |
| updated_utc | 0.0 | 0.0 |
| raw_id | 0.0 | 0.0 |
| raw_file | 0.0 | 0.0 |
| raw_index | 0.0 | 0.0 |

| Published column | Missing % |
| --- | --- |
| museum | 0.0 |
| object_id | 0.0 |
| title | 0.0 |
| date_text | 0.0 |
| period | 1.27 |
| dynasty_text | 55.08 |
| medium | 0.0 |
| raw_id | 0.0 |
| raw_file | 0.0 |
| raw_index | 0.0 |
| start_year | 0.0 |
| end_year | 0.0 |
| era | 0.0 |
| date_basis | 0.0 |
| uncertain | 0.0 |
| label_dynasty | 60.15 |
| updated_utc | 0.0 |
| dynasty | 62.69 |
| match_rule | 0.0 |

Clean start years span -3500 to -305. Clean end years span -3000 to 400. 277 rejected source rows are preserved.

![Missingness](figures/04_missing.png)

![Start years](figures/05_before_after.png)
