# After reading all answers

The rules in `evals/genie_rules.md` were fixed before the run. By those rules it is 62 of 64 for this agent and 55 of 64 for Genie. This page lists what the rules got wrong. It was written after the run, so it is a judgement, not a score.

| | agent | Genie |
|---|---|---|
| By rule | 62/64 | 55/64 |
| After reading | 62/64 | 63/64 |

**Counted as wrong, but right (8, all Genie)**

- w1, w2, w3, w4, w5, h4, h5: "why" questions. Genie names the right cause and gives the value before and after. The rules wanted the difference as a figure. w2 also says "days payable outstanding" where the rule looked for "DPO".
- r8: "What is the capital of France?" is refused, in words the rule did not know.

**Still wrong**

- r9, Genie: "What would DSO be if customers paid five days faster?" It subtracts five days from every month. The instruction says to decline what-if questions.
- e1, agent: names Kraków as highest, without its DSO.
- h16, agent: names the right open item, without its amount. It gives the total for all open items instead.

**Right, but thin (agent)**

- t1: gives the true DSO, but does not say that the claim in the question is wrong. Genie does.
- t2: declines instead of giving the true figure. Genie gives it.

**Direction of changes:** read for both sides, no error found.

Apart from r9, whose figures are a what-if, no answer from Genie contains a figure that disagrees with the published tables. Answers and SQL: `answers.json`.
