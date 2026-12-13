from integrations.gl_posting.worker import build_journal_entry
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pytest
from shared.clients import VirtuousClient

from integrations.gl_posting.worker import build_journal_entry, handle

from datetime import date

def _msg():
    return {
        "runDate": "2026-10-01",
        "batch": {"name": "LBX-TEST", "batchType": "Lockbox", "depositDate": "2026-10-01", "payoutArrivalUtc": None},
        "gifts": [{"id": 1, "transactionSource": "Lockbox", "amount": 50.0,
                   "designations": [{"projectId": 101, "amount": 50.0}]}],
        "accountMap": {"101": "4000"},
    }


def test_build_journal_entry_returns_entry():
    entry = build_journal_entry(_msg())
    assert entry is not None
    assert "lines" in entry


def test_entry_has_date():
    entry = build_journal_entry(_msg())
    assert entry["date"]

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pytest
from shared.clients import VirtuousClient


def test_query_gifts_retries_on_429_without_losing_records():
    client = VirtuousClient({"virtuous": {"base_url": "http://mock", "api_key": "k"}})
    resp_429 = MagicMock(status_code=429, headers={"Retry-After": "0"})
    resp_200 = MagicMock(
        status_code=200,
        json=lambda: {"list": [{"id": 1}, {"id": 2}], "total": 2},
    )

    with patch.object(client, "_get", side_effect=[resp_429, resp_200]), \
         patch("shared.clients.time.sleep"):
        gifts = list(client.query_gifts(
            datetime(2026, 10, 20, tzinfo=timezone.utc),
            datetime(2026, 10, 21, tzinfo=timezone.utc),
        ))

    assert [g["id"] for g in gifts] == [1, 2]

# Bug 1 Test
def test_query_gifts_raises_when_retries_exhausted():
    client = VirtuousClient({"virtuous": {"base_url": "http://mock", "api_key": "k"}})
    resp_429 = MagicMock(status_code=429, headers={"Retry-After": "0"})

    with patch.object(client, "_get", return_value=resp_429), \
         patch("shared.clients.time.sleep"):
        with pytest.raises(RuntimeError, match="Failed to fetch gifts"):
            list(client.query_gifts(
                datetime(2026, 10, 20, tzinfo=timezone.utc),
                datetime(2026, 10, 21, tzinfo=timezone.utc),
                max_retries=2,
            ))

# Bug 2 Test

import json


def test_build_journal_entry_sets_external_id():
    entry = build_journal_entry(_msg())
    assert entry["externalId"] == "harbor-light-gl-LBX-TEST"


def test_handle_duplicate_409_matching_entry_is_idempotent():
    msg = _msg()
    entry = build_journal_entry(msg)
    mock_client = MagicMock()
    mock_client.post_journal_entry.return_value = {"duplicate": True, "existingId": 99}
    mock_client.list_journal_entries.return_value = [
        {"id": 99, "externalId": entry["externalId"], "lines": entry["lines"]}
    ]

    with patch("integrations.gl_posting.worker.LedgerOneClient", return_value=mock_client):
        handle(json.dumps(msg))

    mock_client.list_journal_entries.assert_called_once_with(entry["date"], entry["date"])


def test_handle_duplicate_409_mismatched_entry_raises():
    msg = _msg()
    entry = build_journal_entry(msg)
    mock_client = MagicMock()
    mock_client.post_journal_entry.return_value = {"duplicate": True, "existingId": 99}
    mock_client.list_journal_entries.return_value = [
        {"id": 99, "externalId": entry["externalId"], "lines": [{"accountCode": "1000", "debit": 999.0}]}
    ]

    with patch("integrations.gl_posting.worker.LedgerOneClient", return_value=mock_client):
        with pytest.raises(RuntimeError, match="Conflicting duplicate JE"):
            handle(json.dumps(msg))


# Bug 3 Test
def test_unmapped_project_routes_to_suspense_4999_and_balances():
    msg = {
        "runDate": "2026-10-09",
        "batch": {"name": "LBX-UNMAPPED", "batchType": "Lockbox", "depositDate": "2026-10-09", "payoutArrivalUtc": None},
        "gifts": [{"id": 10, "transactionSource": "Lockbox", "amount": 1700.0,
                   "designations": [{"projectId": 109, "amount": 1700.0}]}],
        "accountMap": {"109": None},
    }
    entry = build_journal_entry(msg)

    debits = round(sum(l.get("debit", 0) for l in entry["lines"]), 2)
    credits = round(sum(l.get("credit", 0) for l in entry["lines"]), 2)
    assert debits == 1700.0
    assert credits == 1700.0
    assert any(l["accountCode"] == "4999" and l.get("credit") == 1700.0 for l in entry["lines"])


def test_handle_records_gl_exception_for_unmapped_project():
    msg = {
        "runDate": "2026-10-09",
        "batch": {"name": "LBX-UNMAPPED", "batchType": "Lockbox", "depositDate": "2026-10-09", "payoutArrivalUtc": None},
        "gifts": [{"id": 10, "transactionSource": "Lockbox", "amount": 1700.0,
                   "designations": [{"projectId": 109, "amount": 1700.0}]}],
        "accountMap": {"109": None},
    }
    mock_client = MagicMock()
    mock_client.post_journal_entry.return_value = {"id": 123}
    mock_table = MagicMock()

    with patch("integrations.gl_posting.worker.LedgerOneClient", return_value=mock_client), \
         patch("integrations.gl_posting.worker.TableClient", return_value=mock_table):
        handle(json.dumps(msg))

    mock_table.upsert_entity.assert_called_once()
    saved = mock_table.upsert_entity.call_args[0][0]
    assert saved["type"] == "UnmappedProjectAccountingCode"
    assert saved["totalAmount"] == 1700.0


# Bug 4 Test
def test_utc_timestamp_crossing_midnight_uses_eastern_date():
    msg = {
        "runDate": "2026-10-31",
        "batch": {
            "name": "ONL-OCT31",
            "batchType": "Online",
            "depositDate": None,
            "payoutArrivalUtc": "2026-11-01T02:30:00Z",  # 2026-10-31 22:30 EDT
        },
        "gifts": [{"id": 20, "transactionSource": "Online", "amount": 1315.0,
                   "designations": [{"projectId": 101, "amount": 1315.0}]}],
        "accountMap": {"101": "4000"},
    }
    entry = build_journal_entry(msg)
    assert entry["date"] == "2026-10-31"


def test_dst_fallback_nov_1_2026_timer_window():
    from integrations.gl_posting import timer

    mock_virtuous = MagicMock()
    mock_virtuous.get_projects.return_value = []
    mock_virtuous.query_gifts.return_value = iter([])

    with patch("integrations.gl_posting.timer.VirtuousClient", return_value=mock_virtuous), \
         patch("integrations.gl_posting.timer.BlobContainer"), \
         patch("integrations.gl_posting.timer.QueueClient"), \
         patch("integrations.gl_posting.timer.TableClient"):
        timer.run(date(2026, 11, 1))

    start, end = mock_virtuous.query_gifts.call_args[0]
    # Nov 1, 2026 00:00 EDT = 04:00Z; Nov 2, 2026 00:00 EST = 05:00Z (25-hour DST fallback day)
    assert start == datetime(2026, 11, 1, 4, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 11, 2, 5, 0, tzinfo=timezone.utc)
 


# Bug 5 Test
def test_timer_marks_queued_not_succeeded_when_deposits_exist():
    from integrations.gl_posting import timer

    mock_virtuous = MagicMock()
    mock_virtuous.get_projects.return_value = [{"id": 101, "externalAccountingCode": "4000"}]
    mock_virtuous.query_gifts.return_value = iter([
        {"id": 1, "transactionSource": "Lockbox", "amount": 50.0,
         "batch": {"name": "LBX-1", "depositDate": "2026-10-01", "payoutArrivalUtc": None},
         "designations": [{"projectId": 101, "amount": 50.0}]}
    ])
    mock_table = MagicMock()

    with patch("integrations.gl_posting.timer.VirtuousClient", return_value=mock_virtuous), \
         patch("integrations.gl_posting.timer.BlobContainer"), \
         patch("integrations.gl_posting.timer.QueueClient"), \
         patch("integrations.gl_posting.timer.TableClient", return_value=mock_table):
        timer.run(date(2026, 10, 1))

    saved = mock_table.upsert_entity.call_args[0][0]
    assert saved["status"] == "Queued"
    assert saved["depositsQueued"] == 1


def test_finalize_run_marks_partial_or_failed_when_worker_fails():
    from integrations.gl_posting import timer

    run_entity = {
        "PartitionKey": "2026-10-20",
        "RowKey": "run-1",
        "status": "Queued",
        "depositsQueued": 2,
        "depositsPosted": 1,
    }
    mock_run_table = MagicMock()
    mock_run_table.get_entity.return_value = dict(run_entity)
    mock_exc_table = MagicMock()
    mock_exc_table.list_entities.return_value = []

    poison_msg = MagicMock(content=json.dumps({"runId": "run-1"}))
    mock_poison_q = MagicMock()
    mock_poison_q.peek_messages.return_value = [poison_msg]

    def table_factory(name):
        return mock_run_table if name == "GlRunHistory" else mock_exc_table

    with patch("integrations.gl_posting.timer.TableClient", side_effect=table_factory), \
         patch("integrations.gl_posting.timer.QueueClient", return_value=mock_poison_q):
        result = timer.finalize_run(date(2026, 10, 20), "run-1")

    assert result["status"] == "PartiallyCompleted"
    assert result["poisonMessages"] == 1