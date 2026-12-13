# Harbor Light Ministries: Virtuous integrations

*Handoff notes from James, last updated October 30, 2026*

Hi, and welcome. This repo holds the integrations we host for Harbor Light Ministries. I'm leaving Friday, so here's what you need to know.

## What's here

| Integration | Status | What it does |
|---|---|---|
| `integrations/gl_posting` | Live since September | Nightly: posts gift revenue from Virtuous to LedgerOne (their accounting system), one journal entry per bank deposit. SOW: `docs/SOW_GL_Posting.md` |
| `integrations/caging_intake` | Signed, not started | Nightly: MailPoint (their caging vendor) checks into Virtuous import batches with suggested donor matches. SOW: `docs/SOW_Caging_Intake.md` |

Shared pieces (API clients, storage, logging, the LLM helper) live in `shared/`. The idea is that every customer integration reuses them.

## How it's deployed

In production each integration is an Azure Function App. Locally everything runs as plain Python:

| Folder / file | In Azure this is |
|---|---|
| `integrations/*/timer.py` | Timer-triggered Function (runs nightly at 02:00 Eastern) |
| `integrations/*/worker.py` | Queue-triggered Function |
| `shared/storage.py` | Azure Table, Queue and Blob Storage (local SQLite and files under `state/`) |
| `shared/functions_host.py` | The Functions runtime's queue retry and poison-queue behaviour |
| `shared/log.py` | Application Insights |
| `mocks/` | The real Virtuous, LedgerOne and MailPoint APIs (local fakes, don't edit) |

## Running it

Python 3.11+.

```
pip install -r requirements.txt
python run.py reset                      # load the production history you're inheriting
python run.py gl --date 2026-10-14       # run one night of the GL job
python -m pytest
```

`python run.py` with no arguments lists every command. `reset` restores `state/` to a copy of production as of Nov 2, so you can always get back to where you started. `reset --empty` gives you a clean ledger to replay into.

What's in the production copy:
- LedgerOne journal entries posted since Oct 1 (the `je` table in `state/mock_systems.db`; or use the LedgerOne API)
- `GlRunHistory` (Table storage) and the raw gift pulls for each night (`state/blobs/gl-pulls/`)

## Notes

- API docs for all three systems are in `docs/api/`.
- Oct 14: I got a timeout alert on the morning of the 15th, so I re-ran Oct 14 by hand around 9:12am to be safe.
- Tests are thin. I meant to get to them.
- Harbor Light's contact for finance is Dana Whitfield (controller). Development team contact is Priya Shah (data manager).

Good luck!
James
