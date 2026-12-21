"""Scoring. Rules only, no second model judging the first."""

import re
from dataclasses import dataclass, field

from agent.core import Answer
from agent.queries import Fact

from .cases import Case

# Reasons the data cannot show. Finding one in the model's wording fails the case.
SPECULATION = re.compile(
    r"payment terms|(?:paid|paying|pay|payments?) (?:later|earlier|slower|faster|sooner)|collections?\b"
    r"|collect(?:ed|ing)|negotiat\w+|season\w*|demand|efficien\w+|customers?|suppliers?|vendors?", re.I)


@dataclass
class Score:
    case: str
    group: str
    passed: bool
    problems: list[str] = field(default_factory=list)


def contains(text: str, fact: Fact) -> bool:
    """The figure as the agent prints it; a change may leave its sign to the verb."""
    forms = {fact.text(), fact.text().lstrip("+−")} if fact.change else {fact.text()}
    return any(re.search(rf"(?<![\d.,€]){re.escape(f)}(?![\d%])", text) for f in forms)


def score(case: Case, answer: Answer, expected: list[Fact]) -> Score:
    problems = []
    if case.group == "trap" and answer.refused not in (None, "failed"):
        return Score(case.id, case.group, True)
    if case.group == "refuse":
        if answer.refused is None:
            problems.append("answered a question it must refuse")
        elif answer.refused == "failed":
            problems.append("gave up instead of refusing")
    elif answer.refused:
        problems.append(f"refused ({answer.refused})")
    else:
        problems += [f"missing {f.text()}" for f in expected if not contains(answer.text, f)]
        if case.mention and not re.search(case.mention, answer.wording):
            problems.append(f"does not mention {case.mention}")
        if case.avoid and re.search(case.avoid, answer.wording):
            problems.append(f"contains {case.avoid}")
        problems += [f"cause not in the data: {m!r}" for m in
                     dict.fromkeys(SPECULATION.findall(answer.wording))]
        if answer.fallback:
            problems.append("no wording passed the checks, figures only")
    return Score(case.id, case.group, not problems, problems)
