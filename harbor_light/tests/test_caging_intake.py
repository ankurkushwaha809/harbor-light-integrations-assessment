from unittest.mock import MagicMock, patch

from integrations.caging_intake.ai_matcher import resolve_with_ai
from integrations.caging_intake.matcher import MatchResult, match_item
from integrations.caging_intake.normalization import normalize_address, normalize_name, parse_scanline
from integrations.caging_intake.staging import stage_item
from shared.llm import LLMNotConfigured
from shared.storage import ResourceNotFoundError


def _contacts():
    return [
        {
            "id": 10234,
            "contactType": "Household",
            "name": "Robert & Linda Smith",
            "individuals": [
                {"firstName": "Robert", "lastName": "Smith", "isPrimary": True},
                {"firstName": "Linda", "lastName": "Smith", "isPrimary": False},
            ],
            "address": {"address1": "412 Magnolia Street", "city": "Charleston", "state": "SC", "postal": "29412"},
        },
        {
            "id": 10500,
            "contactType": "Household",
            "name": "Alice & Bob Carter",
            "individuals": [
                {"firstName": "Alice", "lastName": "Carter", "isPrimary": True},
            ],
            "address": {"address1": "99 Oak Avenue", "city": "Charleston", "state": "SC", "postal": "29401"},
        },
    ]


def test_normalization_helpers():
    assert normalize_name("Dr. Robert J. Smith Jr.") == "robert smith"
    assert normalize_address("412 Magnolia St.", "29412-1111") == ("412 magnolia street", "29412")
    assert parse_scanline("0010234|FALL26") == (10234, "FALL26")
    assert parse_scanline("0000000|FALL26") == (None, "FALL26")


def test_deterministic_match_high_for_spouse_with_reply_card():
    contacts = _contacts()
    by_id = {c["id"]: c for c in contacts}
    item = {
        "itemId": "MP-1109-0001",
        "payer": {"name": "LINDA SMITH", "address1": "412 Magnolia St", "postal": "29412"},
        "replyDevice": {"scanline": "0010234|FALL26"},
    }
    res = match_item(item, contacts, by_id)
    assert res.confidence == "High"
    assert res.suggested_contact_id == 10234
    assert res.appeal_code == "FALL26"


def test_conflicting_reply_card_triggers_review_and_ai():
    contacts = _contacts()
    by_id = {c["id"]: c for c in contacts}
    item = {
        "itemId": "MP-1109-0002",
        "payer": {"name": "ALICE CARTER", "address1": "99 Oak Ave", "postal": "29401"},
        "replyDevice": {"scanline": "0010234|FALL26"},
    }
    res = match_item(item, contacts, by_id)
    assert res.confidence == "Review"
    assert res.needs_ai is True
    assert res.suggested_contact_id == 10500


def test_new_donor_without_plausible_match():
    contacts = _contacts()
    by_id = {c["id"]: c for c in contacts}
    item = {
        "itemId": "MP-1109-0003",
        "payer": {"name": "ZACHARY QUINTO", "address1": "777 Pine Boulevard", "postal": "90210"},
        "replyDevice": None,
    }
    res = match_item(item, contacts, by_id)
    assert res.confidence == "New"
    assert res.suggested_contact_id is None


def test_ai_matcher_rejects_hallucinated_contact_id(tmp_path):
    item = {"itemId": "MP-X1", "payer": {"name": "ALICE CARTER"}, "replyDevice": None}
    det = MatchResult(
        suggested_contact_id=10500,
        confidence="Review",
        reason="Uncertain",
        needs_ai=True,
        candidates=[{"id": 10500, "name": "Alice Carter", "contactType": "Household", "individuals": [], "address": {}}],
    )
    fake_cache = tmp_path / "cache.json"

    with patch("integrations.caging_intake.ai_matcher.CACHE_PATH", fake_cache), \
         patch("integrations.caging_intake.ai_matcher.chat", return_value={
             "suggestedContactId": 999999,
             "matchConfidence": "High",
             "matchReason": "Hallucinated ID",
         }):
        final_res, used_api = resolve_with_ai(item, det)

    assert used_api is True
    assert final_res.confidence == "Review"
    assert final_res.suggested_contact_id == 10500


def test_ai_matcher_handles_llm_not_configured(tmp_path):
    item = {"itemId": "MP-X2", "payer": {"name": "ALICE CARTER"}, "replyDevice": None}
    det = MatchResult(
        suggested_contact_id=10500,
        confidence="Review",
        reason="Uncertain",
        needs_ai=True,
        candidates=[{"id": 10500, "name": "Alice Carter", "contactType": "Household", "individuals": [], "address": {}}],
    )
    fake_cache = tmp_path / "cache.json"

    with patch("integrations.caging_intake.ai_matcher.CACHE_PATH", fake_cache), \
         patch("integrations.caging_intake.ai_matcher.chat", side_effect=LLMNotConfigured("missing env")):
        final_res, used_api = resolve_with_ai(item, det)

    assert used_api is False
    assert final_res.confidence == "Review"
    assert final_res.suggested_contact_id == 10500


def test_staging_flags_revised_amount_without_duplicating():
    mock_virtuous = MagicMock()
    mock_staged_table = MagicMock()
    mock_staged_table.get_entity.side_effect = ResourceNotFoundError("not in local")
    mock_corr_table = MagicMock()

    def table_factory(name):
        return mock_staged_table if name == "CagingStagedItems" else mock_corr_table

    deposit = {"depositId": "DEP-20261111-R1", "depositDate": "2026-11-11", "revisionOf": "DEP-20261111"}
    item = {"itemId": "MP-1111-0012", "amount": 15.0, "checkNumber": "1001", "payer": {"name": "TEST"}}
    remote_staged = {"MP-1111-0012": {"externalId": "MP-1111-0012", "amount": 10.0}}
    match_res = MatchResult(suggested_contact_id=None, confidence="New", reason="New donor")

    with patch("integrations.caging_intake.staging.TableClient", side_effect=table_factory):
        outcome = stage_item(mock_virtuous, 3, "DEP-20261111", deposit, item, match_res, remote_staged)

    assert outcome == "correction"
    mock_virtuous.add_import_gift.assert_not_called()
    mock_corr_table.upsert_entity.assert_called_once()
    saved = mock_corr_table.upsert_entity.call_args[0][0]
    assert saved["originalAmount"] == 10.0
    assert saved["revisedAmount"] == 15.0
    assert saved["delta"] == 5.0