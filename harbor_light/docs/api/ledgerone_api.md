# LedgerOne API (local mock)

Base URL `http://127.0.0.1:8702`. Header `X-Api-Key: hl-ledgerone-sandbox`. No rate limit.

LedgerOne is Harbor Light's accounting system (fictional).

## Accounts

`GET /v1/accounts`: chart of accounts (`code`, `name`, `type`).

## Journal entries

`POST /v1/journal-entries`

```json
{
  "externalId": "optional-your-unique-key",
  "date": "2026-10-13",
  "memo": "Virtuous deposit LBX-20261013",
  "lines": [
    {"accountCode": "1010", "debit": 9290.00, "description": "Deposit LBX-20261013"},
    {"accountCode": "4000", "credit": 6120.00, "description": "Deposit LBX-20261013"},
    {"accountCode": "4100", "credit": 3170.00, "description": "Deposit LBX-20261013"}
  ]
}
```

- Each line has exactly one positive `debit` or `credit`. Debits must equal credits.
- Unknown account codes are rejected with `422`.
- `externalId` is optional. If supplied and an entry with the same `externalId` already exists, the API returns `409 Conflict` with `{"existingId": 123}` and does not create a new entry.
- Returns `201 {"id": 124, "externalId": "..."}`.

`GET /v1/journal-entries?from=YYYY-MM-DD&to=YYYY-MM-DD`: a JSON list of entries by entry date, inclusive; each has `id`, `externalId`, `date`, `memo`, `lines` and `postedUtc`.

Posted entries cannot be edited or deleted through the API. Corrections are made with new entries (reversing or adjusting), as accountants expect.
