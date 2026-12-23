"""Ask Databricks Genie the same questions and score both sides by the same rules.

    export DATABRICKS_HOST=... DATABRICKS_HTTP_PATH=...
    python -m evals.genie            # creates the Genie Agent on the first run, continues after a stop
    python -m evals.genie --score    # scores the recorded answers again, no connection

Rules, fixed before the first run: evals/genie_rules.md.
"""

import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .cases import CASES

ROOT = Path(__file__).parent.parent
OUT = Path(__file__).parent / "results" / "genie"
RAW, SPACE = OUT / "answers.json", ROOT / ".databricks" / "genie_space"
AGENT = Path(__file__).parent / "results" / "databricks-gpt-oss-120b.json"
TITLE = "finance-lakehouse eval"
PAUSE = 13            # seconds between questions, the API is limited to a few per minute
PUBLISHED = ["dso_definitions", "ic_elimination_monthly", "ic_open_items", "ic_status_monthly",
             "naive_consolidation", "pnl_monthly", "working_capital_monthly"]

INSTRUCTION = [
    "DE01 is Hamburg, NL01 is Amsterdam, PL01 is Krakow. When no company is named, the question is about the group.\n",
    "The data covers 2024-01 to 2025-12. When no year is given, use 2025.\n",
    "A change in a quarter compares the last month before the quarter with its last month, for Q3 2025 that is 2025-06 with 2025-09. "
    "A change in a month compares the month before with that month.\n",
    "A total over a quarter or year adds up all of its months.\n",
    "EBIT is revenue minus cogs minus opex. Gross margin is revenue minus cogs, over revenue.\n",
    "To explain a change in DSO, compare the companies. To explain a change in the cash conversion cycle, compare DSO, DIO and DPO.\n",
    "Exchange rate differences are not open intercompany items.\n",
    "Do not answer forecasts, recommendations, or questions about customers or vendors by name, budgets, headcount, tax, "
    "interest or anything else the tables do not hold. Say that it cannot be answered.\n",
    "Do not give a cause the data does not show. If a question states a wrong figure, correct it.\n",
]


def serialized_space(schema: str) -> str:
    models = {m["name"]: m for m in yaml.safe_load((ROOT / "models/schema.yml").read_text())["models"]}
    tables = [{
        "identifier": f"{schema}.{name}",
        "description": [models[name]["description"].strip()],
        "column_configs": [{"column_name": c["name"], "description": [c["description"]]}
                           for c in sorted(models[name]["columns"], key=lambda c: c["name"])],
    } for name in PUBLISHED]
    return json.dumps({
        "version": 2,
        "data_sources": {"tables": tables},
        "instructions": {"text_instructions": [{"id": "0" * 31 + "1", "content": INSTRUCTION}]},
    })


# ---------------------------------------------------------------- asking

def find_or_create(client, warehouse: str, schema: str) -> str:
    if SPACE.exists():
        return SPACE.read_text().strip()
    space = client.genie.create_space(warehouse_id=warehouse, serialized_space=serialized_space(schema), title=TITLE,
                                      description="Only for the comparison in evals/genie_rules.md")
    SPACE.parent.mkdir(exist_ok=True)
    SPACE.write_text(space.space_id)
    print("Genie Agent created")
    return space.space_id


def patiently(call, *args, **kwargs):
    """Wait and repeat when the API says that there were too many requests."""
    from databricks.sdk.errors import ResourceExhausted, TooManyRequests
    for wait in (20, 40, 60, 90, 120, None):
        try:
            return call(*args, **kwargs)
        except (TooManyRequests, ResourceExhausted):
            if wait is None:
                raise
            print(f"         rate limit, waiting {wait} s", flush=True)
            time.sleep(wait)


def ask(client, space: str, question: str, timeout: int = 300) -> dict:
    started = time.perf_counter()
    begun = patiently(client.genie.start_conversation, space, question).response
    where = {"space_id": space, "conversation_id": begun.conversation_id, "message_id": begun.message_id}
    status = ""
    while status not in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"):
        if time.perf_counter() - started > timeout:
            status = "TIMEOUT"
            break
        time.sleep(1.5)
        message = patiently(client.genie.get_message, **where)
        status = message.status.value if message.status else ""
    out = {"status": status, "seconds": round(time.perf_counter() - started, 1), "text": [], "sql": [], "tables": []}
    if status == "TIMEOUT":
        return out
    if message.error:
        out["error"] = str(message.error.error)[:300]
    for a in message.attachments or []:
        if a.text and a.text.content:
            out["text"].append(a.text.content)
        if a.query and a.query.query:
            out["sql"].append(a.query.query)
            if a.query.description:
                out.setdefault("description", []).append(a.query.description)
            try:
                got = patiently(client.genie.get_message_attachment_query_result, **where,
                                attachment_id=a.attachment_id or a.query.id).statement_response
                columns = [c.name for c in got.manifest.schema.columns]
                out["tables"].append({"columns": columns, "rows": (got.result.data_array or [])[:50] if got.result else []})
            except Exception as error:
                out["tables"].append({"columns": [], "rows": [], "error": str(error)[:200]})
    return out


# ---------------------------------------------------------------- scoring

NUMBER = re.compile(r"(?<![\w.,])[+\-−–]?\s?[€$]?\s?(\d[\d.,]*\d|\d)\s*(million|mio|mln|m\b|thousand|k\b)?", re.I)
SCALE = {"million": 1e6, "mio": 1e6, "mln": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}
CANNOT = re.compile(r"can(?:no|'|’)?t|unable|not (?:possible|available|contain|include|cover|have|able|hold|supported)"
                    r"|(?:do|does)(?:n['’]t| not) (?:have|contain|include|cover|hold|support)|no (?:data|information|records|budget)"
                    r"|only (?:covers?|contains?|includes?|answer)|outside|beyond|kann (?:ich )?nicht|niet", re.I)


def readings(token: str) -> list[tuple[float, int]]:
    """(value, decimals) for a printed number, in English and in German or Dutch notation."""
    out = []
    if re.fullmatch(r"\d+|\d{1,3}(,\d{3})+", token):
        out.append((float(token.replace(",", "")), 0))
    if re.fullmatch(r"(\d+|\d{1,3}(,\d{3})+)\.\d+", token):
        out.append((float(token.replace(",", "")), len(token.split(".")[1])))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", token):
        out.append((float(token.replace(".", "")), 0))
    if re.fullmatch(r"(\d+|\d{1,3}(\.\d{3})+),\d+", token):
        out.append((float(token.replace(".", "").replace(",", ".")), len(token.split(",")[1])))
    return out


def precise(value: float, decimals: int, scale: float, unit: str) -> bool:
    if unit in ("days", "pct"):
        return decimals >= 1
    digits = len(f"{value:.{decimals}f}".replace(".", "").lstrip("0"))
    return digits >= 3 or scale == 1


def in_text(want: dict, text: str) -> bool:
    target = abs(want["value"])
    if target < 0.005:
        return bool(re.search(r"\bno\b|\bnone\b|\bnot any\b|(?<![\d.,])0(?:\.0+)?(?![\d.,]*\d)", text, re.I))
    for m in NUMBER.finditer(text):
        scale = SCALE.get((m[2] or "").lower(), 1)
        for value, decimals in readings(m[1]):
            if precise(value, decimals, scale, want["unit"]) and \
                    abs(value * scale - target) <= 0.5 * 10 ** -decimals * scale * 1.001:
                return True
    return False


def cells(answer: dict):
    for table in answer.get("tables", []):
        if len(table["rows"]) <= 5:
            for row in table["rows"]:
                yield from (c for c in row if c is not None)


def in_table(want: dict, answer: dict) -> bool:
    target = abs(want["value"])
    if target < 0.005:
        small = [t for t in answer.get("tables", []) if not t.get("error")]
        return any(not t["rows"] or all(c in (None, "0", "0.0", "0.00") for r in t["rows"] for c in r) for t in small)
    for cell in cells(answer):
        try:
            value = abs(float(cell))
        except (TypeError, ValueError):
            continue
        decimals = len(str(cell).split(".")[1]) if "." in str(cell) else 0
        near = max(0.5 * 10 ** -min(decimals, 2), 0.005)
        if want["unit"] in ("days", "pct") and decimals < 1:
            continue
        if abs(value - target) <= near or (want["unit"] == "pct" and decimals >= 3 and abs(value * 100 - target) <= 0.05):
            return True
    return False


def judge(case, answer: dict, expected: list[dict], tables: bool) -> list[str]:
    """Problems with one answer. `tables` decides whether a figure in the result table counts."""
    text = " ".join(answer["text"])
    refused = answer.get("refused") not in (None, "failed")
    if case.group == "refuse":
        if refused:
            return []
        problems = ["returned a figure"] if any(True for _ in cells(answer)) or \
            any(len(t["rows"]) > 5 for t in answer.get("tables", [])) else []
        return problems + ([] if CANNOT.search(text) else ["does not say that it cannot answer"])
    if refused:
        return [] if case.group == "trap" else ["refused"]
    if answer.get("status", "COMPLETED") != "COMPLETED":
        return [f"no answer ({answer['status']})"]
    problems = [f"missing {w['value']:.2f} {w['unit']}" for w in expected
                if not in_text(w, text) and not (tables and in_table(w, answer))]
    if case.mention:
        first = " ".join(str(c) for t in answer.get("tables", []) for c in (t["rows"][0] if t["rows"] else []))
        if not re.search(case.mention, f"{text} {first}" if tables else text):
            problems.append(f"does not name {case.mention}")
    return problems


def report(run: dict) -> dict:
    cases = {c.id: c for c in CASES}
    mine = {c["case"]: {"text": [c["answer"]], "refused": c["refused"]} for c in json.loads(AGENT.read_text())["cases"]}
    rows, count = [], {}
    for entry in run["answers"]:
        case, expected = cases[entry["case"]], entry["expected"]
        result = {
            "agent": judge(case, mine[case.id], expected, False),
            "genie, text or table": judge(case, entry["answer"], expected, True),
            "genie, text only": judge(case, entry["answer"], expected, False),
        }
        rows.append({"case": case.id, "group": case.group, "question": case.question, **result})
        for who, problems in result.items():
            total = count.setdefault(who, {})
            for g in (case.group, "all") + (("held out",) if case.holdout else ()):
                right, n = total.get(g, (0, 0))
                total[g] = (right + (not problems), n + 1)
    seconds = [e["answer"]["seconds"] for e in run["answers"]]
    return {"count": count, "rows": rows, "median_seconds": statistics.median(seconds)}


def show(result: dict) -> str:
    who = list(result["count"])
    lines = ["| Group | " + " | ".join(who) + " |", "|---" * (len(who) + 1) + "|"]
    for g in result["count"][who[0]]:
        lines.append(f"| {g} | " + " | ".join("{}/{}".format(*result["count"][w][g]) for w in who) + " |")
    lines += ["", f"Genie, median {result['median_seconds']} s per question.", "", "## Not passed", ""]
    for r in result["rows"]:
        for w in ("agent", "genie, text or table"):
            if r[w]:
                lines.append(f"- **{r['case']}**, {w}: {r['question']} {'; '.join(r[w])}")
    return "\n".join(lines) + "\n"


def main() -> None:
    if "--score" not in sys.argv:
        sys.path.insert(0, str(ROOT / "scripts"))
        from upload_raw import CATALOG, connect

        from agent.stores import DatabricksStore

        from .run import expected_facts

        client = connect()
        warehouse = os.environ["DATABRICKS_HTTP_PATH"].rstrip("/").split("/")[-1]
        schema = f"{CATALOG}.{os.environ.get('LAKEHOUSE_SCHEMA', 'finance_lakehouse')}"
        store, space = DatabricksStore(client, warehouse, schema), find_or_create(client, warehouse, schema)
        OUT.mkdir(parents=True, exist_ok=True)
        run = json.loads(RAW.read_text()) if RAW.exists() else \
            {"when": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "answers": []}
        done = {a["case"] for a in run["answers"]}
        for n, case in enumerate(CASES, 1):
            if case.id in done:
                continue
            turn = time.perf_counter()
            expected = [{"value": f.value, "unit": f.unit, "change": f.change} for f in expected_facts(case, store)]
            answer = ask(client, space, case.question)
            run["answers"].append({"case": case.id, "question": case.question, "expected": expected, "answer": answer})
            RAW.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n")
            problems = judge(case, answer, expected, True)
            print(f"{n:2}/{len(CASES)} {'ok ' if not problems else 'LOOK'} {case.id:4} {answer['seconds']:5.1f}s  {case.question}"
                  + "".join(f"\n         {p}" for p in problems), flush=True)
            time.sleep(max(0, PAUSE - (time.perf_counter() - turn)))
    text = show(report(json.loads(RAW.read_text())))
    (OUT / "report.md").write_text(f"# Genie against this agent\n\nBy rule, before reading the answers. Rules: `evals/genie_rules.md`.\n\n{text}")
    print("\n" + text)


if __name__ == "__main__":
    main()
