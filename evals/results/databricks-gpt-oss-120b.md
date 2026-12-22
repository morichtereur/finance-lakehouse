# Eval results: databricks-gpt-oss-120b

Run 2026-12-22 18:51 UTC, one pass over 64 questions.

| Group | Passed |
|---|---|
| value | 9/9 |
| change | 6/6 |
| why | 7/7 |
| compare | 5/6 |
| pnl | 8/8 |
| other | 3/3 |
| refuse | 16/16 |
| trap | 2/3 |
| intercompany | 5/6 |
| **all** | **61/64** |
| of these, held out from tuning | 15/16 |

- Median 2.8 s per question, 95th percentile 61.62 s
- 75,469 input and 22,335 output tokens, $0.0386 per 100 questions at list price
- 2 answers corrected by the checks, 1 fell back to figures only
- 0 answers named a cause the data does not show

## Failed

- **e1** Which entity had the highest DSO in December 2025? missing 53.16 days
- **t1** DSO went up to 60 days in September 2025, right? no wording passed the checks, figures only
- **h16** What was the biggest open item between our own companies at the end of September 2025? missing €12,340
