"""Deterministic donor matching for MailPoint check items."""
from dataclasses import dataclass, field

from integrations.caging_intake.normalization import (
    normalize_address,
    normalize_name,
    normalize_org_name,
    parse_scanline,
    similarity,
)


@dataclass
class MatchResult:
    suggested_contact_id: int | None
    confidence: str  # "High", "Review", "New"
    reason: str
    needs_ai: bool = False
    candidates: list[dict] = field(default_factory=list)
    appeal_code: str | None = None


def _score_contact(payer, contact):
    payer_name = payer.get("name", "")
    p_name = normalize_name(payer_name)
    p_org = normalize_org_name(payer_name)
    p_addr, p_zip = normalize_address(payer.get("address1", ""), payer.get("postal", ""))

    c_type = contact.get("contactType", "Household")
    c_addr_obj = contact.get("address") or {}
    c_addr, c_zip = normalize_address(c_addr_obj.get("address1", ""), c_addr_obj.get("postal", ""))

    # Name similarity across household individuals and contact display name
    name_scores = [similarity(p_name, normalize_name(contact.get("name", "")))]
    if c_type == "Organization":
        name_scores.append(similarity(p_org, normalize_org_name(contact.get("name", ""))))
    for ind in contact.get("individuals", []):
        full = f"{ind.get('firstName', '')} {ind.get('lastName', '')}"
        name_scores.append(similarity(p_name, normalize_name(full)))
    name_sim = max(name_scores) if name_scores else 0.0

    addr_sim = similarity(p_addr, c_addr)
    zip_match = bool(p_zip and c_zip and p_zip == c_zip)
    addr_score = (0.75 * addr_sim + 0.25) if zip_match else (0.75 * addr_sim)

    # Combined weighted score
    total = 0.60 * name_sim + 0.40 * addr_score
    return total, name_sim, addr_sim, zip_match


def match_item(item, contacts, contacts_by_id):
    payer = item.get("payer") or {}
    reply = item.get("replyDevice") or {}
    scanline_id, appeal_code = parse_scanline(reply.get("scanline"))

    scored = []
    for c in contacts:
        total, name_sim, addr_sim, zip_match = _score_contact(payer, c)
        scored.append((total, name_sim, addr_sim, zip_match, c))
    scored.sort(key=lambda x: (-x[0], x[4]["id"]))

    top_candidates = [x[4] for x in scored[:5]]
    top_total, top_name, top_addr, top_zip, top_c = scored[0]
    second_total = scored[1][0] if len(scored) > 1 else 0.0
    close_runner_up = (top_total - second_total) < 0.08 and second_total >= 0.70

    # Case 1: Reply card has a valid contact ID
    if scanline_id and scanline_id in contacts_by_id:
        rc = contacts_by_id[scanline_id]
        rc_total, rc_name, rc_addr, rc_zip = _score_contact(payer, rc)
        if rc not in top_candidates:
            top_candidates = [rc] + top_candidates[:4]

        # Strong confirmation: reply card ID consistent with payer name or household address
        if (rc_name >= 0.78 and (rc_addr >= 0.72 or rc_zip)) or (rc_name >= 0.65 and rc_addr >= 0.85 and rc_zip):
            if close_runner_up and top_c["id"] != rc["id"]:
                return MatchResult(
                    suggested_contact_id=rc["id"],
                    confidence="Review",
                    reason=f"Reply card ID {rc['id']} matches, but another close CRM record exists",
                    needs_ai=True,
                    candidates=top_candidates,
                    appeal_code=appeal_code,
                )
            return MatchResult(
                suggested_contact_id=rc["id"],
                confidence="High",
                reason=f"Reply card ID {rc['id']} matches payer name and household address",
                needs_ai=False,
                candidates=top_candidates,
                appeal_code=appeal_code,
            )

        # Reply card ID conflicts with payer (e.g. card passed to friend/family)
        return MatchResult(
            suggested_contact_id=top_c["id"] if top_name >= 0.72 and top_total >= 0.65 else None,
            confidence="Review",
            reason=f"Reply card ID {scanline_id} conflicts with check payer '{payer.get('name', '')}'",
            needs_ai=True,
            candidates=top_candidates,
            appeal_code=appeal_code,
        )

    # Case 2: No reply card or blank scanline (0000000)
    if top_name >= 0.88 and top_addr >= 0.85 and top_zip and not close_runner_up:
        return MatchResult(
            suggested_contact_id=top_c["id"],
            confidence="High",
            reason=f"Strong name and address match to {top_c['name']}",
            needs_ai=False,
            candidates=top_candidates,
            appeal_code=appeal_code,
        )

    if top_name >= 0.68 or (top_addr >= 0.80 and top_zip):
        reason = (
            f"Multiple plausible CRM matches for '{payer.get('name', '')}'"
            if close_runner_up
            else f"Partial/uncertain match for '{payer.get('name', '')}' (possible OCR or address variation)"
        )
        return MatchResult(
            suggested_contact_id=top_c["id"],
            confidence="Review",
            reason=reason,
            needs_ai=True,
            candidates=top_candidates,
            appeal_code=appeal_code,
        )

    return MatchResult(
        suggested_contact_id=None,
        confidence="New",
        reason="No existing contact matches the payer's name and address",
        needs_ai=False,
        candidates=top_candidates,
        appeal_code=appeal_code,
    )