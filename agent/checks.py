"""Checks on the text the model writes.

The model writes placeholders such as {F3} and never a figure. Code fills them
in. Then the finished text is read again and every number in it has to be a
query result or a period that was queried.
"""

import re

from .periods import PERIOD, period_is_covered
from .queries import ENTITIES, Fact

PLACEHOLDER = re.compile(r"\{(F\d+)\}")
FACT_TEXT = re.compile(r"[+−-]?€?\d[\d,]*(?:\.\d+)?(?: days|%|m\b)?")
ENTITY = re.compile("|".join(ENTITIES))
WORDS = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty"
    r"|hundred|thousand|million|billion|percent|half|halved|third|twice|doubled|tripled)\b"
    r"(?!(?: |-)(?:entities|companies|formulas|definitions|methods|components|drivers|parts|months?\b|quarters?\b))",
    re.I)
# Reasons the data cannot show, such as "customers paid faster".
SPECULATION = re.compile(
    r"payment terms|(?:paid|paying|pay|payments?) (?:later|earlier|slower|faster|sooner)|collections?\b"
    r"|collect(?:ed|ing)|negotiat\w+|season\w*|demand|efficien\w+|customers?|suppliers?|vendors?", re.I)
ORDER = re.compile(r"\b(?:listed|after GROUP|below GROUP)\b", re.I)
HALF_YEAR = re.compile(r"\b(?:first|second) half\b|\ball three\b", re.I)
UP = re.compile(r"\b(rose|rises|risen|increas\w+|grew|grown|climbed|higher|lengthened)\b", re.I)
DOWN = re.compile(r"\b(fell|falls|fallen|decreas\w+|declin\w+|dropped|lower|shortened|shrank)\b", re.I)


def check_draft(draft: str, facts: dict[str, Fact], months: set[str]) -> list[str]:
    """Problems with a draft that still has its placeholders. Empty means fine."""
    problems = []
    used = PLACEHOLDER.findall(draft)
    problems += [f"{{{f}}} does not exist" for f in dict.fromkeys(used) if f not in facts]
    if ORDER.search(draft):
        problems.append("don't mention the order of the results")
    problems += [f"cause not in the data: {c!r}" for c in dict.fromkeys(SPECULATION.findall(draft))]
    if not used:
        problems.append("the answer uses no figure from the results")

    bare = ENTITY.sub(" ", PLACEHOLDER.sub(" ", draft))
    problems += [f"period not covered by the queries: {m[0]}"
                 for m in PERIOD.finditer(bare) if not period_is_covered(m, months)]
    bare = PERIOD.sub(" ", bare)
    problems += [f"figure typed by hand: {n}" for n in re.findall(r"\d[\d.,]*", bare)]
    problems += [f"quantity in words: {m[0]}" for m in WORDS.finditer(HALF_YEAR.sub(" ", bare))]

    # A clause that says "rose" next to one negative change contradicts the data.
    for clause in re.split(r"[.;,]\s| while | whereas | but | and | as ", draft):
        changes = [facts[f] for f in PLACEHOLDER.findall(clause) if f in facts and facts[f].change]
        up, down = bool(UP.search(clause)), bool(DOWN.search(clause))
        if len(changes) == 1 and up != down:
            if (up and changes[0].value < 0) or (down and changes[0].value > 0):
                problems.append(f"direction contradicts the data: {clause.strip()!r}")
    return problems


BY = r"(?: \w+ly)?(?: by)? "   # "fell by", "rose sharply by", "fell"


def tidy(draft: str) -> str:
    """Some models write non-breaking hyphens and spaces, which hide words from the checks."""
    return re.sub("[\u2010\u2011]", "-", re.sub("[\u00a0\u202f\u2009]", " ", draft))


def fill(draft: str, facts: dict[str, Fact]) -> str:
    """Insert the figures. "fell by {F3}" loses the sign, because the verb carries it."""
    def size_only(word: re.Pattern, positive: bool, text: str) -> str:
        def insert(m: re.Match) -> str:
            fact = facts[m["id"]]
            agrees = fact.change and fact.value != 0 and (fact.value > 0) == positive
            return m["verb"] + (fact.text().lstrip("+−") if agrees else m["slot"])
        return re.sub(rf"(?P<verb>{word.pattern}{BY})(?P<slot>\{{(?P<id>F\d+)\}})", insert, text, flags=re.I)

    draft = size_only(DOWN, False, size_only(UP, True, draft))
    return PLACEHOLDER.sub(lambda m: facts[m[1]].text(), draft)


def check_answer(answer: str, facts: dict[str, Fact], months: set[str]) -> list[str]:
    """Independent of the draft check: every number in the final text is accounted for."""
    allowed = {f.text() for f in facts.values()}
    rest = answer
    for fact in facts.values():            # a size without its sign needs the matching verb
        if fact.change and fact.value != 0:
            verb = (UP if fact.value > 0 else DOWN).pattern
            size = re.escape(fact.text().lstrip("+−"))
            rest = re.sub(rf"{verb}{BY}{size}(?![\d%])", " ", rest, flags=re.I)
    for text in sorted(allowed, key=len, reverse=True):
        rest = re.sub(rf"(?<![\d.,€+−]){re.escape(text)}(?![\d%])", " ", rest)
    rest = ENTITY.sub(" ", rest)
    bad = [m[0] for m in PERIOD.finditer(rest) if not period_is_covered(m, months)]
    return bad + FACT_TEXT.findall(PERIOD.sub(" ", rest))
