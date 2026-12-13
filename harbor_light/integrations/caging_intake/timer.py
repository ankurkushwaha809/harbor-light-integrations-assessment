"""Caging intake (Part 2): MailPoint deposits -> Virtuous import batches."""
from collections import Counter

from integrations.caging_intake.ai_matcher import resolve_with_ai
from integrations.caging_intake.matcher import match_item
from integrations.caging_intake.staging import get_or_create_batch, stage_item
from shared import clock
from shared.clients import MailPointClient, VirtuousClient
from shared.log import get_logger
from shared.storage import TableClient

log = get_logger("caging_intake.timer")


def run(date_from, date_to):
    """Pull MailPoint deposits in [date_from, date_to], match donors, and stage idempotently."""
    mailpoint = MailPointClient()
    virtuous = VirtuousClient()
    run_id = clock.now().strftime("%Y%m%dT%H%M%S%f")

    deposits = mailpoint.list_deposits(date_from.isoformat(), date_to.isoformat())
    deposits.sort(key=lambda d: (d["createdUtc"], d["depositId"]))

    contacts = list(virtuous.iter_all_contacts())
    contacts_by_id = {c["id"]: c for c in contacts}
    batch_cache = {b["name"]: b["id"] for b in virtuous.list_import_batches()}
    remote_gifts_by_batch = {}

    stats = Counter()
    ai_api_calls = 0
    ai_evaluated = 0

    for deposit in deposits:
        batch_id, logical_id, batch_cache = get_or_create_batch(virtuous, deposit, batch_cache)
        if batch_id not in remote_gifts_by_batch:
            existing_gifts = virtuous.list_import_gifts(batch_id)
            remote_gifts_by_batch[batch_id] = {
                g["externalId"]: g for g in existing_gifts if g.get("externalId")
            }

        remote_staged = remote_gifts_by_batch[batch_id]
        for item in mailpoint.iter_items(deposit["depositId"]):
            existing = remote_staged.get(item["itemId"])
            if existing and round(float(existing["amount"]), 2) == round(float(item["amount"]), 2):
                stats["duplicate"] += 1
                continue
            det = match_item(item, contacts, contacts_by_id)
            if det.needs_ai:
                ai_evaluated += 1
            final_match, used_api = resolve_with_ai(item, det)
            if used_api:
                ai_api_calls += 1

            outcome = stage_item(
                virtuous,
                batch_id,
                logical_id,
                deposit,
                item,
                final_match,
                remote_staged,
            )
            stats[outcome] += 1
            if outcome == "staged":
                stats[f"tier_{final_match.confidence}"] += 1

    summary = {
        "PartitionKey": date_to.isoformat(),
        "RowKey": run_id,
        "status": "Succeeded",
        "depositsSeen": len(deposits),
        "staged": stats["staged"],
        "duplicatesSkipped": stats["duplicate"],
        "correctionsFlagged": stats["correction"],
        "highCount": stats["tier_High"],
        "reviewCount": stats["tier_Review"],
        "newCount": stats["tier_New"],
        "aiEvaluated": ai_evaluated,
        "aiApiCalls": ai_api_calls,
    }
    TableClient("CagingRunHistory").upsert_entity(summary)
    log.info(
        "Caging run %s..%s complete: staged=%s (High=%s Review=%s New=%s) skipped=%s corrections=%s ai=%s",
        date_from,
        date_to,
        summary["staged"],
        summary["highCount"],
        summary["reviewCount"],
        summary["newCount"],
        summary["duplicatesSkipped"],
        summary["correctionsFlagged"],
        summary["aiEvaluated"],
    )
    return summary