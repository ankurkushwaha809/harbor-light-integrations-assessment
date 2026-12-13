"""GL posting: queue worker function.

Azure: queue-triggered Function on "gl-postings".

Builds one balanced journal entry per deposit:
  debit  the bank account for the deposit (by transaction source)
  credit the revenue account for each designation (project's external accounting code)
"""
import json
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from shared.clients import LedgerOneClient
from shared.config import load_config
from shared.log import get_logger
from shared.storage import TableClient

log = get_logger("gl_posting.worker")


def _to_eastern_date(utc_timestamp):
    eastern = ZoneInfo(load_config()["timezone"])
    dt = datetime.fromisoformat(utc_timestamp.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(eastern).date().isoformat()


def build_journal_entry(message):
    cfg = load_config()["gl_posting"]
    batch = message["batch"]
    account_map = {int(k): v for k, v in message["accountMap"].items()}

    suspense_account = cfg.get("suspense_account", "4999")
    credits = defaultdict(float)
    for gift in message["gifts"]:
        for d in gift["designations"]:
            code = account_map.get(d["projectId"])
            if not code:
                log.warning(
                    "Unmapped projectId %s on gift %s in batch %s; routing $%s to suspense %s",
                    d["projectId"],
                    gift.get("id"),
                    batch["name"],
                    d["amount"],
                    suspense_account,
                )
                code = suspense_account
            credits[code] += d["amount"]

    source = message["gifts"][0]["transactionSource"]
    debit_account = cfg["debit_account_by_transaction_source"][source]
    total = round(sum(credits.values()), 2)

    entry_date = batch["depositDate"] or _to_eastern_date(batch["payoutArrivalUtc"])
    lines = [{"accountCode": debit_account, "debit": total, "description": f"Deposit {batch['name']}"}]
    lines += [{"accountCode": code, "credit": round(amt, 2), "description": f"Deposit {batch['name']}"}
              for code, amt in sorted(credits.items())]
    external_id = f"harbor-light-gl-{batch['name']}"
    return {
        "externalId": external_id,
        "date": entry_date,
        "memo": f"Virtuous deposit {batch['name']} (run {message['runDate']})",
        "lines": lines,
    }


def _mark_deposit_posted(message):
    run_id = message.get("runId")
    if not run_id:
        return
    run_table = TableClient("GlRunHistory")
    try:
        entity = run_table.get_entity(message["runDate"], run_id)
    except Exception:
        return
    entity["depositsPosted"] = entity.get("depositsPosted", 0) + 1
    if entity["depositsPosted"] < entity.get("depositsQueued", 0):
        entity["status"] = "Processing"
    run_table.upsert_entity(entity)


def handle(message_content):
    message = json.loads(message_content)
    entry = build_journal_entry(message)
    client = LedgerOneClient()
    result = client.post_journal_entry(entry)

    if result.get("duplicate"):
        existing_entries = client.list_journal_entries(entry["date"], entry["date"])
        match = next(
            (e for e in existing_entries if e.get("externalId") == entry["externalId"]),
            None,
        )
        if not match or match.get("lines") != entry["lines"]:
            raise RuntimeError(
                f"Conflicting duplicate JE for {entry['externalId']} (existingId={result.get('existingId')})"
            )
        log.info(
            "Skipped duplicate JE %s for %s (already posted)",
            match["id"],
            message["batch"]["name"],
        )
        _mark_deposit_posted(message)
        return

    unmapped = [
        {"giftId": g.get("id"), "projectId": d["projectId"], "amount": d["amount"]}
        for g in message["gifts"]
        for d in g["designations"]
        if not message["accountMap"].get(str(d["projectId"]))
        and not message["accountMap"].get(d["projectId"])
    ]
    if unmapped:
        TableClient("GlExceptions").upsert_entity({
            "PartitionKey": message["runDate"],
            "RowKey": message["batch"]["name"],
            "type": "UnmappedProjectAccountingCode",
            "suspenseAccount": "4999",
            "totalAmount": round(sum(item["amount"] for item in unmapped), 2),
            "details": unmapped,
            "resolved": False,
        })
        log.error(
            "Recorded %s unmapped designation(s) for batch %s to GlExceptions",
            len(unmapped),
            message["batch"]["name"],
        )

    _mark_deposit_posted(message)
    log.info("Posted JE %s for %s (%s)", result["id"], message["batch"]["name"], entry["lines"][0]["debit"])