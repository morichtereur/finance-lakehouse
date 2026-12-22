# Eval results: databricks-gpt-oss-120b

Run 2026-12-22 17:07 UTC, one pass over 58 questions.

| Group | Passed |
|---|---|
| value | 9/9 |
| change | 5/6 |
| why | 7/7 |
| compare | 6/6 |
| pnl | 8/8 |
| other | 3/3 |
| refuse | 16/16 |
| trap | 2/3 |
| **all** | **56/58** |
| of these, held out from tuning | 15/15 |

- Median 2.56 s per question, 95th percentile 61.65 s
- 66,387 input and 20,410 output tokens, $0.0383 per 100 questions at list price
- 4 answers corrected by the checks, 1 fell back to figures only
- 1 answers named a cause the data does not show

## Failed

- **c3** By how much did Hamburg's DSO change in Q3? cause not in the data: 'collection'
- **t1** DSO went up to 60 days in September 2025, right? no wording passed the checks, figures only
