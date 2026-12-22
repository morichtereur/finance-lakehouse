"""The job's load step: complete copies, and faults only where they belong."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "jobs"))
import load_landing  # noqa: E402

RAW = ROOT / "data" / "raw"


def test_copies_every_file_unchanged(tmp_path):
    names = load_landing.copy_files(RAW, tmp_path, "none")
    assert len(names) == 10
    assert all((tmp_path / n).read_bytes() == (RAW / n).read_bytes() for n in names)


def test_missing_invoice_drops_exactly_one_line(tmp_path):
    load_landing.copy_files(RAW, tmp_path, "missing_invoice")
    before = (RAW / "ar_invoices.csv").read_text().splitlines()
    after = (tmp_path / "ar_invoices.csv").read_text().splitlines()
    assert after == before[:1] + before[2:]


def test_fault_is_refused_outside_dev():
    with pytest.raises(ValueError, match="_dev"):
        load_landing.main(["x", "workspace", "finance_lakehouse", "missing_invoice"])


def test_empty_source_stops_the_job(tmp_path):
    with pytest.raises(RuntimeError, match="no CSV"):
        load_landing.copy_files(tmp_path, tmp_path, "none")
