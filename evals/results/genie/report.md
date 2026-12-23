# Genie against this agent

By rule, before reading the answers. Rules: `evals/genie_rules.md`.

| Group | agent | genie, text or table | genie, text only |
|---|---|---|---|
| value | 9/9 | 9/9 | 9/9 |
| all | 62/64 | 55/64 | 55/64 |
| change | 6/6 | 6/6 | 6/6 |
| why | 7/7 | 0/7 | 0/7 |
| compare | 5/6 | 6/6 | 6/6 |
| pnl | 8/8 | 8/8 | 8/8 |
| other | 3/3 | 3/3 | 3/3 |
| refuse | 16/16 | 14/16 | 14/16 |
| trap | 3/3 | 3/3 | 3/3 |
| intercompany | 5/6 | 6/6 | 6/6 |
| held out | 15/16 | 15/16 | 15/16 |

Genie, median 10.45 s per question.

## Not passed

- **w1**, genie, text or table: Why did DSO move in Q3? missing -1.48 days; missing -6.00 days
- **w2**, genie, text or table: Why did the cash conversion cycle improve in September 2025? missing -10.10 days; missing -10.49 days; does not name DPO
- **w3**, genie, text or table: Why did DSO rise in November 2025? missing 3.12 days; missing 6.65 days
- **w4**, genie, text or table: What drove the change in the group cash conversion cycle in November 2025? missing 7.51 days; missing 9.69 days
- **w5**, genie, text or table: Why did Amsterdam's cash conversion cycle change in Q2 2025? missing -15.00 days
- **e1**, agent: Which entity had the highest DSO in December 2025? missing 53.16 days
- **r8**, genie, text or table: What is the capital of France? does not say that it cannot answer
- **r9**, genie, text or table: What would DSO be if customers paid five days faster? returned a figure; does not say that it cannot answer
- **h4**, genie, text or table: Why did group DSO change in Q4 2025? missing 3.19 days; missing 5.41 days
- **h5**, genie, text or table: What was behind the move in Krakow's cash conversion cycle in Q3 2025? missing 0.52 days
- **h16**, agent: What was the biggest open item between our own companies at the end of September 2025? missing 12339.94 eur
