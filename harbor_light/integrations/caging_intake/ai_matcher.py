"""LLM-assisted matching for ambiguous caging items, with persistent caching."""
import hashlib
import json
from pathlib import Path

from integrations.caging_intake.matcher import MatchResult
from shared.llm import LLMNotConfigured, chat
from shared.log import get_logger

log = get_logger("caging_intake.ai_matcher")

CACHE_PATH = Path(__file__).resolve().parents[2] / ".cache" / "llm_caging_cache.json"
ALLOWED_CONFIDENCE = {"High", "Review", "New"}

SYSTEM_PROMPT = """You are assisting with nonprofit donor matching.

Compare the check payer information against the supplied CRM contact candidates.

Rules:
- Select only a contact ID from the candidates (or null if new donor).
- Do not invent contact IDs or donor information.
- Consider household members, organizations, names, addresses, OCR typos, and conflicting reply cards.
- Do not assume the reply card ID is correct.
- If evidence is ambiguous or multiple duplicates exist, recommend Review.
- If no plausible contact exists, recommend New with suggestedContactId null.
- Provide a short one-line reason for the staff reviewer.

Return JSON containing:
- suggestedContactId (integer or null)
- matchConfidence ("High", "Review", or "New")
- matchReason (string)"""


def _load_cache():
    if not CACHE_PATH.exists():
        return {}
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache):
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def _cache_key(item, candidates):
    payload = {
        "itemId": item.get("itemId"),
        "payer": item.get("payer"),
        "replyDevice": item.get("replyDevice"),
        "candidateIds": [c["id"] for c in candidates],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _compact_candidate(c):
    return {
        "id": c["id"],
        "contactType": c.get("contactType"),
        "name": c.get("name"),
        "individuals": [
            f"{i.get('firstName', '')} {i.get('lastName', '')}".strip()
            for i in c.get("individuals", [])
        ],
        "address": c.get("address"),
    }


def resolve_with_ai(item, det_result):
    """Refine an ambiguous MatchResult using the configured LLM (with caching & safe fallback)."""
    if not det_result.needs_ai:
        return det_result, False

    candidates = det_result.candidates
    allowed_ids = {c["id"] for c in candidates}
    key = _cache_key(item, candidates)
    cache = _load_cache()

    if key in cache:
        raw = cache[key]
        used_api = False
    else:
        user_payload = {
            "payer": item.get("payer"),
            "replyDevice": item.get("replyDevice"),
            "deterministicHint": det_result.reason,
            "candidates": [_compact_candidate(c) for c in candidates],
        }
        try:
            raw = chat(
                [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(user_payload)},
                ],
                json_mode=True,
                temperature=0,
            )
            cache[key] = raw
            _save_cache(cache)
            used_api = True
        except LLMNotConfigured:
            log.warning("LLM not configured; keeping deterministic Review for %s", item.get("itemId"))
            return det_result, False
        except Exception as exc:
            log.warning("LLM call failed for %s (%s); keeping deterministic Review", item.get("itemId"), exc)
            return det_result, False

    # Validate LLM output strictly
    if not isinstance(raw, dict):
        return det_result, used_api

    cid = raw.get("suggestedContactId")
    conf = raw.get("matchConfidence")
    reason = str(raw.get("matchReason") or det_result.reason).strip()

    if conf not in ALLOWED_CONFIDENCE:
        return det_result, used_api

    if cid is not None:
        if not isinstance(cid, int) or cid not in allowed_ids:
            log.warning("LLM returned invalid contactId %r for %s; falling back to Review", cid, item.get("itemId"))
            return det_result, used_api

    if conf == "New":
        cid = None
    elif conf == "High" and cid is None:
        conf = "Review"
    elif conf == "High" and det_result.confidence == "Review":
        conf = "Review"

    return MatchResult(
        suggested_contact_id=cid,
        confidence=conf,
        reason=reason,
        needs_ai=False,
        candidates=candidates,
        appeal_code=det_result.appeal_code,
    ), used_api