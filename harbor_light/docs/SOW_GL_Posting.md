# Statement of Work: Virtuous to LedgerOne Post-to-GL Integration

**Customer:** Harbor Light Ministries
**Prepared by:** James (Integrations Engineer, AI Services)
**Status:** Signed, delivered, live since September 2026
**Fee:** $9,500 fixed (includes Azure hosting, monitoring and alerting, first-year support); $2,000/year support from year two

## Executive Summary

Harbor Light Ministries moved from Raiser's Edge to Virtuous in 2025. Its finance team keeps the books in LedgerOne. Before this engagement, the controller exported gifts from Virtuous each month, grouped them by deposit in Excel, and keyed journal entries by hand.

This integration posts gift revenue from Virtuous to LedgerOne automatically every night. Each bank deposit becomes one journal entry, so the controller can tie the general ledger to the bank statement deposit by deposit.

## Scope

- Nightly, one-way sync from Virtuous to LedgerOne. Virtuous is the source of truth; corrections are made in Virtuous.
- Each night processes gifts created or changed during the previous **Harbor Light business day (Eastern time)**.
- **One journal entry per deposit.** Lockbox (check and cash) deposits are identified by their Virtuous batch; online giving deposits by their processor payout batch.
- Journal entry date = the date the deposit hit the bank, in Eastern time.
- Debit: the bank account for the transaction source (Lockbox: 1010 Operating Checking; Online: 1020 Online Giving Deposits).
- Credit: the revenue account in each project's **External Accounting Code** field in Virtuous. Harbor Light maintains these codes in Virtuous.
- **Safe re-runs:** any night can be re-run without creating duplicate entries.
- **Exceptions** (for example, a project with no accounting code) are flagged for staff review and are never silently dropped.
- Hosting, monitoring and alerting on Virtuous's Azure infrastructure. A failed or partial run alerts the Virtuous Services team.

## Out of Scope

- Any data flowing from LedgerOne back into Virtuous.
- Processing fees (the controller books fees from processor statements).
- Changes to gifts after they have posted (amount corrections, redesignations). Finance posts these by hand today; automated adjusting entries are planned as a phase 2.
- Historical backfill before September 2026.

## Risks

- Accounting codes depend on Harbor Light keeping project codes current in Virtuous. New projects created without a code are the most likely source of exceptions.
- Virtuous API rate limits apply during high-volume periods (appeal response peaks, year end).

## Acceptance

Month-end: for each deposit in the month, the journal entries dated in that month equal the bank deposit amount.
