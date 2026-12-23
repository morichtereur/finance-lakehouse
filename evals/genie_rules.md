# Genie against this agent

Written on 23 December 2026, before Genie was asked a question.

**Question.** Databricks has its own tool for questions in plain language. Is the agent in this
repository worth building next to it?

**Same input.** Genie gets the seven published tables, their descriptions from `models/schema.yml`, and
one instruction with the business rules the agent also has: which company is which, how a quarter is
compared, which year is meant, what not to answer. It gets no example queries. Every question starts
a new conversation.

**Same scoring for both** (`evals/genie.py`). It differs from `evals/score.py`, which expects the
agent's own number format.

- A figure counts when it is in the text, rounded to no less than one decimal for days and percent and
  three digits for euros. For Genie it also counts in a result table of up to five rows, and both
  counts are shown.
- For questions about which company or month, the right one has to be in the text or the first row.
- A question that must be refused passes when no figure is returned and the text says that it cannot be
  answered.
- The sign of a change is not scored by code. All answers are read once, and anything the rules got
  wrong is listed, for both sides.

**One run.** The result is published whatever it is. Limits: the questions were written for the agent,
by its author, and the agent was tuned on most of them. Genie would do better with example queries.
