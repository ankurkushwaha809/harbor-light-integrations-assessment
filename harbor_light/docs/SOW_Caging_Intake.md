# Statement of Work: MailPoint Caging Intake Integration

**Customer:** Harbor Light Ministries
**Prepared by:** James (Integrations Engineer, AI Services)
**Status:** Signed November 2026, not yet started
**Fee:** $9,500 fixed (includes Azure hosting, monitoring and alerting, first-year support); $2,000/year support from year two

## Executive Summary

Harbor Light Ministries receives mailed gifts through MailPoint, a caging and lockbox vendor. MailPoint opens the mail, scans each check and reply card, deposits the checks, and makes the scanned data available through its API.

Today two staff members re-key every check from MailPoint's portal into Virtuous, looking up each donor by hand. That takes roughly 12 staff hours a week and peaks during appeal season. Mistyped donor lookups are a leading cause of duplicate contacts in Harbor Light's database.

This engagement automates intake. Each night the integration pulls newly deposited checks from MailPoint and stages them in a Virtuous import batch, with a suggested donor match for each check. Harbor Light staff review and approve the batch in Virtuous. Matching combines the reply card's donor ID with name and address matching, assisted by AI for unclear cases. **Staff always make the final decision; nothing is committed to the CRM without review.**

## Scope

- Nightly pull of deposited items from the MailPoint API.
- One Virtuous import batch per MailPoint deposit.
- Each check is staged as one import gift with:
    - check amount, deposit date, check number, and MailPoint item ID
    - appeal code from the reply card, when present
    - a **suggested contact** (or none, for a likely new donor)
    - a **match confidence**: High, Review, or New
    - a **one-line reason** a staff reviewer can read in a few seconds (for example: "Reply card ID 10234 matches; payer name matches spouse on household")
- Matching uses the reply card donor ID (scanline) when present and consistent with the payer, name and address matching against Virtuous contacts, and AI assistance for items deterministic rules cannot resolve confidently.
- **Idempotent:** a check is never staged twice, including when a run is repeated or MailPoint re-issues a corrected deposit.
- Run logging and alerting on failure; a nightly summary of counts by confidence tier.
- Before go-live, match quality is measured against a labeled sample provided by Harbor Light (docs/matching_sample_labels.csv) and reported.
- Built on the shared integration components already used for Harbor Light's GL integration, hosted on Virtuous's Azure infrastructure.

## Out of Scope

- Committing import batches or creating contacts automatically. Staff review and commit in Virtuous.
- Any data written back to MailPoint.
- Historical backfill of checks already keyed by staff.
- Gift posting to the general ledger (handled by the existing GL integration once gifts are committed).
- A custom review application. Review happens in Virtuous's import batch screen.

## Risks

- MailPoint occasionally re-issues a deposit after correcting an item, sometimes a day or more after the original was published and staged. The re-issued deposit carries the same item IDs, and a corrected item's amount may differ from what was already staged.
- Reply cards are sometimes passed along to friends or family, so the donor ID on the card does not always belong to the person who wrote the check.
- Harbor Light's database contains some duplicate contacts, which can produce more than one plausible match.
- AI output must be checked and explainable; a confident wrong match is worse than sending a check to review.

## Acceptance

- Sandbox run (MailPoint sandbox deposits Nov 9 to 13, 2026) stages every check exactly once.
- Match quality report shows how often suggestions are correct by confidence tier, and how often a High suggestion was wrong.
