"""The README splits the overstated revenue by cause. Worked out here from the raw files."""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")


def rows(entity: str) -> list[dict]:
    with (ROOT / "data" / "raw" / f"gl_{entity}.csv").open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f)
                if r["account"].strip() in ("4000", "4100") and "2025" in r["posting_date"]]


def credit(r: dict) -> float:
    return float(r["credit"].replace(",", ".")) - float(r["debit"].replace(",", "."))


def test_causes_of_the_overstatement():
    rate = {r["month"]: float(r["rate_to_eur"])
            for r in csv.DictReader((ROOT / "data/raw/fx_rates.csv").open(encoding="utf-8")) if r["currency"] == "PLN"}
    hamburg = rows("DE01")
    once = {tuple(r.values()): r for r in hamburg}.values()
    duplicate = sum(map(credit, hamburg)) - sum(map(credit, once))
    krakow = rows("PL01")
    currency = sum(credit(r) - credit(r) / rate[r["posting_date"][:7]] for r in krakow)

    assert f"the duplicate (€{duplicate / 1e6:.1f}m)" in README
    assert f"(€{currency / 1e6:.1f}m)" in README
    assert f"by €{(duplicate + currency) / 1e6:.1f}m" in README
    # What the front page of the portfolio adds up, office by office.
    amsterdam = sum(map(credit, rows("NL01")))
    assert [round(x / 1e6, 1) for x in (sum(map(credit, hamburg)), amsterdam, sum(map(credit, krakow)))] == [25.6, 17.1, 29.3]
    assert [round(x / 1e6, 1) for x in (sum(map(credit, once)), amsterdam, sum(map(credit, krakow)) - currency)] == [23.8, 17.1, 6.6]
