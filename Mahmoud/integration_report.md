# Integration report

## Catalogue stack

Met (200) + Chicago (200) = 400 raw observations. The vertical union preserves a unique source file and offset for each record. After cleaning, 394 keys are unique on (museum, object_id). Cross-museum identity is never inferred.

## Reign intervals

The reference includes 101 usable reign observations. In 16 sections, Wikipedia also gives [proposed dates](../data/interim/section_proposals.csv). The longest fully specified proposal in each such section takes precedence over individual reigns to avoid shrinking the dynasty to its few dated rulers. Equal durations use document order. Other sections use the earliest and latest usable reign years. Grouping sections yields 27 [unique dynasty ranges](../data/interim/dynasty_ranges.csv). Evidence keys identify the one-based table and body row or the paragraph number prefixed with p.

A candidate must contain the full closed object interval. Only a matching museum label can break a tie. Missing or ambiguous cases stay unmatched. The choice of chronology can change assignments.

## Main merge

The full outer join validates many objects to one range on dynasty. Inputs have 394 and 27 rows. It yields 411 rows, including unmatched reference ranges. All reference observations remain in the reign table. The catalogue contains 394 objects.

| Status | Rows |
| --- | --- |
| Matched objects | 147 |
| Museum only | 247 |
| Dynasty only | 17 |

| Assignment | Objects |
| --- | --- |
| no containment | 242 |
| contained | 145 |
| overlap | 5 |
| label breaks tie | 2 |

## Differences from the museum label

2 assigned records have a different normalized source label. Both values are retained. The range match is a chronological inference, not a revision of the museum record. Combined sections for Dynasties 7–8 and 9–10 do not supply individual boundaries.

| museum | object_id | date_text | label_dynasty | dynasty |
| --- | --- | --- | --- | --- |
| Met | 552036 | ca. 2100–2080 B.C. | 9 | 11 |
| Met | 552241 | ca. 2103–2101 BCE | 8 | 11 |
