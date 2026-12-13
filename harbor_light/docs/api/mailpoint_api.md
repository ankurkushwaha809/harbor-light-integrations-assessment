# MailPoint API (local mock, sandbox)

Base URL `http://127.0.0.1:8703`. Header `Authorization: Token mp-sandbox-harborlight`. No rate limit.

MailPoint is Harbor Light's caging and lockbox vendor (fictional). The sandbox holds realistic test deposits for Nov 9 to 13, 2026.

## Deposits

`GET /v1/deposits?depositedOnOrAfter=YYYY-MM-DD&depositedOnOrBefore=YYYY-MM-DD`

```json
{"deposits": [
  {"depositId": "DEP-20261111", "depositDate": "2026-11-11", "status": "Superseded",
   "itemCount": 31, "total": 4885.0, "revisionOf": null, "createdUtc": "2026-11-11T21:00:00Z"},
  {"depositId": "DEP-20261111-R1", "depositDate": "2026-11-11", "status": "Deposited",
   "itemCount": 31, "total": 4890.0, "revisionOf": "DEP-20261111", "createdUtc": "2026-11-12T14:30:00Z"}
]}
```

When MailPoint corrects a deposit it marks the original `Superseded` and issues a revision (`revisionOf`). Revisions keep the same item IDs. A revision can appear a day or more after the original was published, and keeps the original's `depositDate`.

The sandbox follows the simulated clock: a deposit is visible only after its `createdUtc`.

## Items

`GET /v1/deposits/{depositId}/items?cursor=<nextCursor>`: 25 items per page; follow `nextCursor` until it is `null`.

```json
{
  "itemId": "MP-1109-0001", "depositId": "DEP-20261109", "checkNumber": "4411", "amount": 50.0,
  "payer": {"name": "ROBERT J SMITH", "address1": "412 Magnolia St", "city": "Charleston", "state": "SC", "postal": "29412"},
  "memo": "",
  "replyDevice": {"scanline": "0010234|FALL26", "amountWritten": "50.00"},
  "imageUrl": "https://sandbox.mailpoint.example/images/MP-1109-0001.png"
}
```

- `payer` is what is printed on the check, as read by MailPoint's OCR.
- `replyDevice` is `null` when no reply card came with the check. `scanline` is `<7-digit Virtuous contact ID>|<appeal code>`; an ID of `0000000` means a blank (unpersonalized) reply card. `amountWritten` is what the donor wrote on the card, if anything.
- `imageUrl` is not served by the sandbox.
