"""Idempotent Virtuous import batch staging and revision correction tracking."""
from shared.log import get_logger
from shared.storage import ResourceNotFoundError, TableClient

log = get_logger("caging_intake.staging")


def get_or_create_batch(virtuous, deposit, batch_cache=None):
    """Return Virtuous batch ID for the logical deposit (original + revisions share one batch)."""
    logical_id = deposit.get("revisionOf") or deposit["depositId"]
    batch_name = f"MailPoint {logical_id} ({deposit['depositDate']})"

    if batch_cache is None:
        batch_cache = {b["name"]: b["id"] for b in virtuous.list_import_batches()}

    if batch_name in batch_cache:
        return batch_cache[batch_name], logical_id, batch_cache

    created = virtuous.create_import_batch(batch_name, source="MailPoint")
    batch_cache[batch_name] = created["id"]
    log.info("Created Virtuous import batch %s (%s)", created["id"], batch_name)
    return created["id"], logical_id, batch_cache


def stage_item(virtuous, batch_id, logical_id, deposit, item, match_result, remote_staged_by_ext):
    """Stage one check idempotently; flag revisions/corrections without duplicating."""
    item_id = item["itemId"]
    amount = round(float(item["amount"]), 2)
    staged_table = TableClient("CagingStagedItems")

    # 1. Check remote Virtuous staged gifts + local state
    existing_remote = remote_staged_by_ext.get(item_id)
    existing_local = None
    try:
        existing_local = staged_table.get_entity(logical_id, item_id)
    except ResourceNotFoundError:
        pass

    existing = existing_remote or existing_local
    if existing is not None:
        prev_amount = round(float(existing["amount"]), 2)
        if prev_amount != amount:
            delta = round(amount - prev_amount, 2)
            TableClient("CagingCorrections").upsert_entity({
                "PartitionKey": deposit["depositDate"],
                "RowKey": item_id,
                "logicalDepositId": logical_id,
                "originalDepositId": existing.get("depositId", logical_id),
                "revisedDepositId": deposit["depositId"],
                "originalAmount": prev_amount,
                "revisedAmount": amount,
                "delta": delta,
                "checkNumber": item.get("checkNumber"),
                "reason": "Staged gift amount changed in revised MailPoint deposit; API cannot edit/delete staged gifts",
                "resolved": False,
            })
            log.error(
                "CORRECTION REQUIRED for %s (deposit %s): staged=$%.2f, revised=$%.2f (delta=$%+.2f). Not re-staged.",
                item_id,
                deposit["depositId"],
                prev_amount,
                amount,
                delta,
            )
            return "correction"
        return "duplicate"

    # 2. Stage new gift in Virtuous
    payload = {
        "externalId": item_id,
        "amount": amount,
        "giftDate": deposit["depositDate"],
        "checkNumber": item.get("checkNumber"),
        "appealCode": match_result.appeal_code,
        "suggestedContactId": match_result.suggested_contact_id,
        "matchConfidence": match_result.confidence,
        "matchReason": match_result.reason,
        "payer": item.get("payer"),
    }
    created = virtuous.add_import_gift(batch_id, payload)
    remote_staged_by_ext[item_id] = payload

    staged_table.upsert_entity({
        "PartitionKey": logical_id,
        "RowKey": item_id,
        "depositId": deposit["depositId"],
        "batchId": batch_id,
        "virtuousGiftId": created["id"],
        "amount": amount,
        "giftDate": deposit["depositDate"],
        "suggestedContactId": match_result.suggested_contact_id,
        "matchConfidence": match_result.confidence,
        "matchReason": match_result.reason,
    })
    return "staged"