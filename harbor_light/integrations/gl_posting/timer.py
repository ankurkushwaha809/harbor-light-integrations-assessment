"""GL posting: nightly timer function.

Azure: timer-triggered Function, schedule "0 0 2 * * *" (02:00 every night).

Pulls every gift modified during the run date from Virtuous, groups the gifts by
deposit (Virtuous batch), and puts one message per deposit on the gl-postings
queue. worker.py turns each message into a LedgerOne journal entry.
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from shared import clock
from shared.clients import VirtuousClient
from shared.config import load_config
from shared.log import get_logger
from shared.storage import BlobContainer, QueueClient, TableClient

QUEUE = "gl-postings"
log = get_logger("gl_posting.timer")


def run(run_date):
    """run_date: datetime.date of the day to post."""
    run_id = clock.now().strftime("%Y%m%dT%H%M%S%f")
    run_table = TableClient("GlRunHistory")

    try:
        virtuous = VirtuousClient()
        eastern = ZoneInfo(load_config()["timezone"])
        next_day = run_date + timedelta(days=1)
        start = datetime(run_date.year, run_date.month, run_date.day, tzinfo=eastern).astimezone(timezone.utc)
        end = datetime(next_day.year, next_day.month, next_day.day, tzinfo=eastern).astimezone(timezone.utc)

        account_map = {p["id"]: p["externalAccountingCode"] for p in virtuous.get_projects()}
        gifts = list(virtuous.query_gifts(start, end))
        BlobContainer("gl-pulls").upload_blob(f"{run_date.isoformat()}.json", gifts)
        log.info("Fetched %s gifts modified on %s", len(gifts), run_date)

        by_batch = defaultdict(list)
        for g in gifts:
            by_batch[g["batch"]["name"]].append(g)

        q = QueueClient(QUEUE)
        for batch_name, batch_gifts in by_batch.items():
            q.send_message(json.dumps({
                "runDate": run_date.isoformat(),
                "runId": run_id,
                "batch": batch_gifts[0]["batch"],
                "gifts": batch_gifts,
                "accountMap": account_map,
            }))

        status = "Succeeded" if len(by_batch) == 0 else "Queued"
        run_table.upsert_entity({
            "PartitionKey": run_date.isoformat(),
            "RowKey": run_id,
            "status": status,
            "giftsFetched": len(gifts),
            "depositsQueued": len(by_batch),
            "depositsPosted": 0,
            "poisonMessages": 0,
            "exceptions": 0,
        })
        log.info("Queued %s deposits for %s (status=%s)", len(by_batch), run_date, status)
        return run_id
    except Exception as exc:
        run_table.upsert_entity({
            "PartitionKey": run_date.isoformat(),
            "RowKey": run_id,
            "status": "Failed",
            "error": str(exc),
        })
        raise


def finalize_run(run_date, run_id):
    """Update GlRunHistory after queue processing completes."""
    run_table = TableClient("GlRunHistory")
    entity = run_table.get_entity(run_date.isoformat(), run_id)

    poison_msgs = [
        m for m in QueueClient(f"{QUEUE}-poison").peek_messages()
        if json.loads(m.content).get("runId") == run_id
    ]
    exceptions = TableClient("GlExceptions").list_entities(partition_key=run_date.isoformat())
    unresolved = [e for e in exceptions if not e.get("resolved", False)]

    queued = entity.get("depositsQueued", 0)
    posted = entity.get("depositsPosted", 0)
    poison_count = len(poison_msgs)

    if poison_count > 0 or posted < queued:
        status = "Failed" if posted == 0 and queued > 0 else "PartiallyCompleted"
    elif unresolved:
        status = "CompletedWithExceptions"
    else:
        status = "Succeeded"

    entity["status"] = status
    entity["poisonMessages"] = poison_count
    entity["exceptions"] = len(unresolved)
    run_table.upsert_entity(entity)
    log.info("Finalized GL run %s/%s: status=%s posted=%s/%s poison=%s exceptions=%s",
             run_date, run_id, status, posted, queued, poison_count, len(unresolved))
    return entity
    """run_date: datetime.date of the day to post."""
    virtuous = VirtuousClient()
    eastern = ZoneInfo(load_config()["timezone"])
    next_day = run_date + timedelta(days=1)
    start = datetime(run_date.year, run_date.month, run_date.day, tzinfo=eastern).astimezone(timezone.utc)
    end = datetime(next_day.year, next_day.month, next_day.day, tzinfo=eastern).astimezone(timezone.utc)

    account_map = {p["id"]: p["externalAccountingCode"] for p in virtuous.get_projects()}

    gifts = list(virtuous.query_gifts(start, end))
    BlobContainer("gl-pulls").upload_blob(f"{run_date.isoformat()}.json", gifts)
    log.info("Fetched %s gifts modified on %s", len(gifts), run_date)

    by_batch = defaultdict(list)
    for g in gifts:
        by_batch[g["batch"]["name"]].append(g)

    q = QueueClient(QUEUE)
    for batch_name, batch_gifts in by_batch.items():
        q.send_message(json.dumps({
            "runDate": run_date.isoformat(),
            "batch": batch_gifts[0]["batch"],
            "gifts": batch_gifts,
            "accountMap": account_map,
        }))

    TableClient("GlRunHistory").upsert_entity({
        "PartitionKey": run_date.isoformat(),
        "RowKey": clock.now().strftime("%Y%m%dT%H%M%S%f"),
        "status": "Succeeded",
        "giftsFetched": len(gifts),
        "depositsQueued": len(by_batch),
    })
    log.info("Queued %s deposits for %s", len(by_batch), run_date)
