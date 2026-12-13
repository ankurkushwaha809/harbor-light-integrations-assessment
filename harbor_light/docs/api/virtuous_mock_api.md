# Virtuous API (local mock)

Base URL `http://127.0.0.1:8701`. Header `Authorization: Bearer hl-virtuous-sandbox-key`.

This is a simplified stand-in for the Virtuous API. Field names are inspired by the real API but it is **not** the real API.

**Rate limit:** 5 requests per rolling second across all endpoints (reads and writes). Over the limit you get `429 Too Many Requests` with a `Retry-After` header (seconds).

## Gifts

`GET /api/gifts?modifiedSince=YYYY-MM-DDTHH:MM:SSZ&modifiedBefore=YYYY-MM-DDTHH:MM:SSZ&skip=0&take=50`

Gifts whose current version was created or last modified in `[modifiedSince, modifiedBefore)`, sorted by `modifiedDateTimeUtc`, then `id`. `take` max 50. Response: `{"total": 412, "skip": 0, "take": 50, "list": [ ...gifts ]}`.

```json
{
  "id": 500123, "contactId": 10087, "giftType": "Check", "transactionSource": "Lockbox",
  "giftDate": "2026-10-05", "amount": 50.0,
  "designations": [{"projectId": 101, "amount": 50.0}],
  "batch": {"name": "LBX-20261005", "batchType": "Lockbox", "depositDate": "2026-10-05", "payoutArrivalUtc": null},
  "createdDateTimeUtc": "2026-10-05T15:21:07Z", "modifiedDateTimeUtc": "2026-10-05T15:21:07Z"
}
```

- Lockbox batches carry `depositDate` (local date). Online payout batches carry `payoutArrivalUtc` (UTC timestamp) and `depositDate: null`.
- A changed gift is returned with its **current** values only; the API does not tell you what it was before.

## Projects

`GET /api/projects`: all projects. `externalAccountingCode` is the LedgerOne revenue account, or `null` if staff have not set one.

## Contacts

- `GET /api/contacts?skip=0&take=100`: all contacts, paged (`take` max 100). Response `{"total", "skip", "take", "list"}`.
- `GET /api/contacts/search?q=<words>`: up to 20 contacts sharing the most words with `q` across name, individuals, address line 1, postal code and email. Crude keyword search, not a matcher.
- `GET /api/contacts/{id}`

```json
{
  "id": 10234, "contactType": "Household", "name": "Robert & Linda Smith",
  "individuals": [{"firstName": "Robert", "lastName": "Smith", "isPrimary": true},
                  {"firstName": "Linda", "lastName": "Smith", "isPrimary": false}],
  "address": {"address1": "412 Magnolia Street", "city": "Charleston", "state": "SC", "postal": "29412"},
  "email": "robert.smith41@gmail.com", "createdDate": "2021-03-02"
}
```

`contactType` is `Household` or `Organization`.

## Import batches

Staff review import batches in Virtuous, confirm or change each suggested contact, then commit. Committing is done by staff in the Virtuous UI (not available in this mock).

- `POST /api/import-batches` body `{"name": "...", "source": "..."}` returns `{"id": 3, "name": "...", "status": "Pending Review"}`
- `GET /api/import-batches`
- `POST /api/import-batches/{id}/gifts` stages one gift. Body:

```json
{
  "externalId": "MP-1109-0001",
  "amount": 50.0,
  "giftDate": "2026-11-09",
  "checkNumber": "4411",
  "appealCode": "FALL26",
  "suggestedContactId": 10234,
  "matchConfidence": "High",
  "matchReason": "Reply card ID 10234; payer name matches primary individual",
  "payer": {"name": "ROBERT J SMITH", "address1": "412 Magnolia St", "city": "Charleston", "state": "SC", "postal": "29412"}
}
```

`amount` and `giftDate` are required. `matchConfidence` must be `High`, `Review` or `New`. Use `suggestedContactId: null` for a likely new donor. **The API does not prevent duplicates**: posting the same `externalId` twice creates two staged gifts.

- `GET /api/import-batches/{id}/gifts`: the staged gifts, each as it was posted (including `externalId`) plus its `id`. Staged gifts can't be edited or deleted through the API.
