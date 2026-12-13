"""Evaluate caging donor-matching quality against docs/matching_sample_labels.csv."""
import csv
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS_CSV = ROOT / "docs" / "matching_sample_labels.csv"
MOCK_DB = ROOT / "state" / "mock_systems.db"
AZURE_DB = ROOT / "state" / "azure_local.db"


def load_labels(csv_path=LABELS_CSV):
    labels = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            raw = row["correct_contact_id"].strip()
            if raw.upper() == "NEW":
                labels[row["itemId"].strip()] = {"NEW"}
            else:
                labels[row["itemId"].strip()] = {int(x) for x in raw.split("|") if x.strip()}
    return labels


def load_staged_gifts(db_path=MOCK_DB):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute("SELECT id, batch_id, body FROM import_gift ORDER BY id").fetchall()
    finally:
        con.close()
    gifts = []
    for r in rows:
        body = json.loads(r["body"])
        body["_db_id"] = r["id"]
        body["_batch_id"] = r["batch_id"]
        gifts.append(body)
    return gifts


def load_table_stats(db_path=AZURE_DB):
    if not db_path.exists():
        return 0, 0
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        runs = con.execute(
            "SELECT body FROM tables WHERE tbl='CagingRunHistory'"
        ).fetchall()
        corrs = con.execute(
            "SELECT COUNT(*) AS cnt FROM tables WHERE tbl='CagingCorrections'"
        ).fetchone()["cnt"]
    finally:
        con.close()
    ai_total = sum(json.loads(r["body"]).get("aiEvaluated", 0) for r in runs)
    return ai_total, corrs


def _is_correct(gift, expected_set):
    suggested = gift.get("suggestedContactId")
    conf = gift.get("matchConfidence")
    if "NEW" in expected_set:
        return suggested is None and conf in ("New", "Review")
    return suggested in expected_set


def evaluate(labels_path=LABELS_CSV, mock_db=MOCK_DB, azure_db=AZURE_DB):
    labels = load_labels(labels_path)
    gifts = load_staged_gifts(mock_db)

    seen_ext = {}
    duplicate_checks = 0
    for g in gifts:
        ext = g.get("externalId")
        if ext in seen_ext:
            duplicate_checks += 1
        else:
            seen_ext[ext] = g

    total_labeled = 0
    overall_correct = 0
    high_total = 0
    high_correct = 0
    wrong_high = 0
    review_total = 0
    review_correct = 0
    new_expected = 0
    new_identified = 0

    for item_id, expected in labels.items():
        gift = seen_ext.get(item_id)
        if not gift:
            continue
        total_labeled += 1
        conf = gift.get("matchConfidence")
        correct = _is_correct(gift, expected)

        if correct:
            overall_correct += 1

        if conf == "High":
            high_total += 1
            if correct:
                high_correct += 1
            else:
                wrong_high += 1
        elif conf == "Review":
            review_total += 1
            if correct:
                review_correct += 1

        if "NEW" in expected:
            new_expected += 1
            if gift.get("suggestedContactId") is None:
                new_identified += 1

    ai_evaluated, corrections = load_table_stats(azure_db)

    def pct(num, den):
        return round((100.0 * num / den), 1) if den else 0.0

    return {
        "staged_unique_checks": len(seen_ext),
        "labeled_items": total_labeled,
        "overall_accuracy_pct": pct(overall_correct, total_labeled),
        "high_tier_precision_pct": pct(high_correct, high_total),
        "high_total": high_total,
        "wrong_high_matches": wrong_high,
        "review_tier_accuracy_pct": pct(review_correct, review_total),
        "review_total": review_total,
        "new_donor_accuracy_pct": pct(new_identified, new_expected),
        "new_expected": new_expected,
        "duplicate_checks": duplicate_checks,
        "ai_usage": ai_evaluated,
        "correction_exceptions": corrections,
    }


def main():
    m = evaluate()
    print("=== Caging Match-Quality Report ===")
    print(f"Unique staged checks   : {m['staged_unique_checks']}")
    print(f"Labeled items checked  : {m['labeled_items']}")
    print(f"Overall accuracy       : {m['overall_accuracy_pct']}%")
    print(f"High-tier precision    : {m['high_tier_precision_pct']}% ({m['high_total']} High)")
    print(f"Wrong High matches     : {m['wrong_high_matches']}")
    print(f"Review-tier accuracy   : {m['review_tier_accuracy_pct']}% ({m['review_total']} Review)")
    print(f"New-donor accuracy     : {m['new_donor_accuracy_pct']}% ({m['new_expected']} New)")
    print(f"Duplicate checks       : {m['duplicate_checks']}")
    print(f"AI usage (evaluated)   : {m['ai_usage']}")
    print(f"Correction exceptions  : {m['correction_exceptions']}")


if __name__ == "__main__":
    main()