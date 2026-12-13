"""Reconcile October 2026 bank deposits against LedgerOne journal entries."""
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANK_CSV = ROOT / "docs" / "bank_deposits_2026-10.csv"
MOCK_DB = ROOT / "state" / "mock_systems.db"


def load_bank_deposits(csv_path=BANK_CSV):
    with open(csv_path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_journal_entries(db_path=MOCK_DB):
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT id, external_id, entry_date, memo, lines FROM je ORDER BY id"
        ).fetchall()
    finally:
        con.close()

    entries = []
    for r in rows:
        lines = json.loads(r["lines"])
        debits = [l for l in lines if l.get("debit", 0) > 0]
        debit_account = debits[0]["accountCode"] if debits else None
        debit_total = round(sum(float(l.get("debit", 0)) for l in lines), 2)
        entries.append({
            "id": r["id"],
            "external_id": r["external_id"],
            "entry_date": r["entry_date"],
            "memo": r["memo"],
            "debit_account": debit_account,
            "debit_total": debit_total,
        })
    return entries


def reconcile(csv_path=BANK_CSV, db_path=MOCK_DB):
    deposits = load_bank_deposits(csv_path)
    entries = load_journal_entries(db_path)

    discrepancies = []
    bank_total = 0.0
    gl_oct_total = round(
        sum(e["debit_total"] for e in entries if "2026-10-01" <= e["entry_date"] <= "2026-10-31"),
        2,
    )

    for dep in deposits:
        ref = dep["reference"]
        dep_date = dep["deposit_date"]
        acct_code = dep["bank_account"].split()[0]
        expected_amt = round(float(dep["amount"]), 2)
        bank_total = round(bank_total + expected_amt, 2)

        matched = [
            e for e in entries
            if ref in (e["external_id"] or "") or ref in (e["memo"] or "")
        ]
        matched_amt = round(sum(e["debit_total"] for e in matched), 2)
        dates_ok = all(e["entry_date"] == dep_date for e in matched)
        acct_ok = all(e["debit_account"] == acct_code for e in matched)

        if len(matched) != 1 or matched_amt != expected_amt or not dates_ok or not acct_ok:
            discrepancies.append({
                "reference": ref,
                "deposit_date": dep_date,
                "bank_account": acct_code,
                "expected_amount": expected_amt,
                "gl_amount": matched_amt,
                "je_count": len(matched),
                "je_ids": [e["id"] for e in matched],
                "je_dates": [e["entry_date"] for e in matched],
            })

    return {
        "deposit_count": len(deposits),
        "bank_total": bank_total,
        "gl_october_total": gl_oct_total,
        "difference": round(bank_total - gl_oct_total, 2),
        "discrepancies": discrepancies,
    }


def main():
    report = reconcile()
    print(f"Deposits checked : {report['deposit_count']}")
    print(f"Bank deposits    : ${report['bank_total']:,.2f}")
    print(f"LedgerOne Oct GL : ${report['gl_october_total']:,.2f}")
    print(f"Difference       : ${report['difference']:,.2f}")
    print(f"Discrepancies    : {len(report['discrepancies'])}")

    for d in report["discrepancies"]:
        print(
            f"  - {d['deposit_date']} {d['reference']} (acct {d['bank_account']}): "
            f"bank=${d['expected_amount']:,.2f}, gl=${d['gl_amount']:,.2f}, "
            f"JEs={d['je_count']} {d['je_ids']} dates={d['je_dates']}"
        )

    sys.exit(0 if report["difference"] == 0 and not report["discrepancies"] else 1)


if __name__ == "__main__":
    main()