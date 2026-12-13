# Harbor Light Ministries — Engineering Notes

## 1. Work Completed
- **GL integration fixes implemented:**
  - `shared/clients.py`: Added `429` (`Retry-After` + exponential backoff) and `5xx` bounded retries in `VirtuousClient._get()`, `VirtuousClient._post()`, and `query_gifts()`, plus total-count verification so incomplete gift pages raise instead of silently truncating.
  - `integrations/gl_posting/worker.py`: Added stable `externalId` (`harbor-light-gl-{batch['name']}`) and `409` duplicate verification against existing LedgerOne journal entries; routed unmapped project designations (e.g., *Hurricane Relief 2026*, `projectId: 109`) to suspense account `4999` and logged unresolved exceptions to `TableClient("GlExceptions")`.
  - `integrations/gl_posting/timer.py` & `worker.py`: Replaced UTC business-day windows and `payoutArrivalUtc[:10]` slicing with `ZoneInfo("America/New_York")` conversion (handling DST transitions such as Nov 1, 2026).
  - `integrations/gl_posting/timer.py`, `worker.py`, `run.py`: Replaced premature `"Succeeded"` status with `"Queued"`, `"Processing"`, `"Succeeded"`, `"CompletedWithExceptions"`, `"PartiallyCompleted"`, and `"Failed"` backed by poison-queue and `GlExceptions` checks.
  - `scripts/reconcile_gl.py`: Added deposit-level reconciliation comparing all 53 October bank deposits by reference, bank account, date, amount, and JE count.

- **Caging intake functionality implemented:**
  - `integrations/caging_intake/normalization.py`: Name, honorific/suffix, organization, street-abbreviation, ZIP-5, and scanline normalization.
  - `integrations/caging_intake/matcher.py`: Deterministic matching across household individuals, organizations, OCR typos, duplicate CRM records, and conflicting reply cards (`High` / `Review` / `New`).
  - `integrations/caging_intake/ai_matcher.py` & `shared/llm.py`: LLM refinement (`gemini-flash-latest` via native Gemini REST + OpenAI-compatible support) for ambiguous cases only, with persistent caching outside `state/` (`.cache/llm_caging_cache.json`), strict candidate-ID/confidence validation, and safe fallback to `Review`.
  - `integrations/caging_intake/staging.py` & `timer.py`: Logical deposit batching (`revisionOf or depositId`), remote + local deduplication, and revision/correction flagging (`CagingCorrections`) without re-staging.
  - `integrations/caging_intake/evaluation.py`: Automated match-quality evaluation against `docs/matching_sample_labels.csv`.

- **Automated tests completed:**
  - `python -m pytest -v`: **20 passed** (`13` in `tests/test_gl_posting.py`, `7` in `tests/test_caging_intake.py`).

- **Reconciliation results:**
  - Empty-ledger replay (`2026-10-01` to `2026-11-02`) via `scripts/reconcile_gl.py`:
    - Deposits checked: `53`
    - Bank deposits: `$299,020.00`
    - LedgerOne Oct GL: `$299,020.00`
    - Difference: `$0.00` (`0` discrepancies)

- **Match-quality results (with `gemini-flash-latest` LLM + safe `Review` fallback):**
  - Unique staged checks: `150` (0 duplicate checks across 181 raw MailPoint records)
  - Labeled items checked: `58`
  - Overall accuracy: `91.4%`
  - High-tier precision: `100.0%` (`44` High, `0` Wrong High matches)
  - Review-tier accuracy: `44.4%` (`9` Review)
  - New-donor accuracy: `50.0%` (`10` New expected)
  - AI usage (evaluated): `39` ambiguous items
  - Correction exceptions: `1` (`MP-1111-0012`: `$10.00` -> `$15.00`, `+$5.00`)

## 2. Outstanding Work and Trade-offs
- **Known limitations:**
  - LedgerOne does not support editing/deleting posted JEs; historical October corrections must be posted as reversing/adjusting entries.
  - Virtuous import batch API does not support editing/deleting staged gifts or native `externalId` idempotency; revised MailPoint items (like `MP-1111-0012`) are flagged in `CagingCorrections` for manual staff adjustment.
  - Some ambiguous items hit the free-tier Gemini `429` rate limit during the 5-night run and fell back cleanly to deterministic `Review` so no checks were dropped or delayed.
- **Unresolved risks:**
  - Unmapped project `109` (*Hurricane Relief 2026*) currently routes `$3,375.00` across Oct 9–10 to suspense account `4999` until Finance assigns a permanent revenue account and reclasses the suspense balance.
- **Assumptions requiring customer confirmation:**
  - Confirm with Dana Whitfield that routing unmapped projects to `4999 — Contributions - Unmapped (Suspense)` (with `GlExceptions` alerting) is approved as the standard policy.
  - Confirm whether `CagingCorrections` alerts should notify caging staff via email/Slack in production.
- **Recommended next steps:**
  - Configure production `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` in Azure Function App settings with a higher-quota tier.
  - Have Finance post the October historical correcting entries below in LedgerOne.

## 3. Customer Communication — Dana Whitfield
Hi Dana,

I reviewed the October integration history and identified four primary causes of the reconciliation discrepancy: duplicate journal entries, incomplete gift retrieval during API rate limiting, missing accounting codes for Hurricane Relief, and incorrect timezone handling.

**Fixes Implemented & Verified:**
- **Rate Limiting & Pagination:** Updated our Virtuous API client to honor `Retry-After` headers with bounded retries and verify total gift counts before posting, preventing partial deposits like October 20 (`$30,340` missing).
- **Idempotency (`externalId`):** Added unique `externalId` keys per deposit batch and `409` verification so manual reruns cannot create duplicate journal entries.
- **Unmapped Projects (Suspense `4999`):** Instead of silently dropping gifts for *Hurricane Relief 2026* (`projectId: 109`), the integration now routes unmapped amounts to `4999 — Contributions - Unmapped (Suspense)` and logs an exception for staff review. Please confirm if you approve this suspense-account handling.
- **Eastern Timezone Conversion:** Updated both the nightly window and payout date calculation to use `America/New_York` instead of UTC so end-of-month online deposits (such as October 31) post to the correct month.
- **Reconciliation Verification:** Replaying October against an empty ledger reconciled all 53 bank deposits (`$299,020.00`) with a `$0.00` difference.

**Correcting Entries Needed in Inherited LedgerOne:**
1. **Reverse duplicate Oct 14 entries:** Post reversing entries for Journal Entries **25** (`$5,575.00` Lockbox) and **26** (`$2,020.00` Online).
2. **Adjust missing Hurricane Relief amounts:** Post adjusting entries for the `$3,375.00` omitted from entries **15** (`$1,700.00`), **16** (`$1,525.00`), and **17** (`$150.00`) once you confirm the permanent revenue account for Hurricane Relief 2026.
3. **Post missing Oct 20 Lockbox amount:** Post an adjusting entry for the missing `$30,340.00` associated with entry **35** using the correct revenue account allocations.
4. **Correct Oct 31 month cutoff:** Reverse November entry **55** (`$1,315.00`) and post the corresponding entry dated **October 31, 2026**, per your month-end close procedures.

Best regards,  
Integrations Engineering — Virtuous

## 4. Product Feedback for Virtuous
- **Idempotent Import Gift Staging & Pending Gift Updates:** The Virtuous import-batches API (`POST /api/import-batches/{id}/gifts`) currently does not enforce uniqueness on `externalId` and does not provide a `PATCH`/`DELETE` endpoint for pending (`Pending Review`) staged gifts. Supporting `externalId` deduplication (returning `409 Conflict` like LedgerOne) and allowing controlled updates to un-committed staged gifts would eliminate client-side reconciliation workarounds when caging vendors like MailPoint issue deposit revisions.

## 5. AI-Assisted Development
- **AI tools used:** AI coding assistant inside VS Code.
- **Requirements and context supplied:** Assessment instructions, SOWs (`SOW_GL_Posting.md`, `SOW_Caging_Intake.md`), API docs (`virtuous_mock_api.md`, `mailpoint_api.md`, `ledgerone_api.md`), and existing Python modules.
- **How generated code and recommendations were validated:** Every change was validated incrementally using `pytest` unit tests (20 tests), full October GL replay + `scripts/reconcile_gl.py` (`$0.00` difference across 53 deposits), and 5-night caging sandbox runs + `evaluation.py` (`150` unique checks, `0` duplicates, `1` flagged correction).
- **One incorrect AI-generated recommendation and how it was identified and corrected:** During Part 1, the initial rate-limit fix added `429` retry handling only inside `VirtuousClient.query_gifts()`, leaving `VirtuousClient.get_projects()` unprotected. When running the full October replay (`python run.py gl --from 2026-10-01 --to 2026-11-02`), the October 5 run crashed with `429 Client Error: Too Many Requests` on `/api/projects`. I caught this from the replay traceback and moved the `Retry-After` / backoff retry logic into `VirtuousClient._get()` and `_post()` so all Virtuous endpoints are protected.

## 6. Time Spent
- **Part 1 — GL integration:** ~1.5 hours
- **Part 2 — Caging integration:** ~2.0 hours
- **Part 3 — Documentation:** ~0.5 hours
- **Total time:** ~4.0 hours
