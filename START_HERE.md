# Integrations Engineer, AI Services: Take-Home Assessment

Thanks for taking this on. This is a realistic slice of the job: you inherit live integrations for a nonprofit customer, fix what's broken, deliver newly signed work, and explain it all clearly. In the panel interview you'll walk us through what you did and why.

Everything here is fictional: the customer, people, data, and the LedgerOne and MailPoint systems. The Virtuous API is a simplified local mock, not the real API.

## Time

**Spend no more than 6 hours.** The work is sized to fit, but we'd rather see well-chosen, solid work than everything half-done. If you run out of time, stop and write down what you'd do next; how you prioritize is part of what we look at. Suggested split:

| Part | Suggested time |
|---|---|
| 1. Stabilize the GL integration | about 2 hours |
| 2. Build the caging intake from the signed SOW | about 3.5 hours |
| 3. Wrap-up notes | about 30 minutes |

## AI tools

AI tools are allowed and expected: coding assistants, chat, agents, anything. We care about how well you direct them and how you check their output, not whether you typed every line.

Part 2 requires AI as part of your contact matching. Bring any provider: a free Gemini API key works, as does a local model via Ollama, OpenAI, or anything else. `shared/llm.py` works with any OpenAI-compatible endpoint. We grade your design, not your model, so a small local model is fine. All data is synthetic, so free tiers that train on inputs are fine to use.

## Setup (about 5 minutes)

```
cd harbor_light
python -m venv .venv
.venv\Scripts\activate          (Windows)   or   source .venv/bin/activate   (Mac/Linux)
pip install -r requirements.txt
python run.py reset
python run.py
python -m pytest
```

`python run.py` lists the commands; the tests should pass.

Then read `harbor_light/README.md` (handoff notes from the engineer who built it).

You may change anything in the repo, including `run.py` and the existing tests, except `mocks/`, which stands in for third-party systems.

## The scenario

You've just joined Virtuous's AI Services team and inherited Harbor Light Ministries from James, who left last week. Two things land on your desk on your first Monday:

1. An email from Harbor Light's controller: October doesn't tie out (`docs/controller_email.md`).
2. A signed SOW for a new integration James never started (`docs/SOW_Caging_Intake.md`).

## Part 1: Stabilize the GL integration

The GL integration (`integrations/gl_posting`) is live and posting to LedgerOne every night. Find out what's wrong, fix it, and prove it.

Deliver:
- Fixes to the code, with tests that would have caught the problems.
- A way to prove October now ties out to `docs/bank_deposits_2026-10.csv` (a script is ideal). Note that posted LedgerOne entries can't be edited or deleted.
- A short list of issues ranked by customer impact, including any you found but didn't fix.
- What Dana needs to do about the entries already posted in LedgerOne (you don't need to post the corrections).

Prove your fix by replaying from an empty ledger (`python run.py reset --empty`, then `python run.py gl --from 2026-10-01 --to 2026-11-02`). You don't need to migrate the inherited production state to your new design.

## Part 2: Build the caging intake

Build `integrations/caging_intake` to the signed SOW (`docs/SOW_Caging_Intake.md`). `python run.py caging` runs it night by night against the MailPoint sandbox deposits for Nov 9 to 13, the way production would: each night it calls your `run(date_from, date_to)` with the window from Nov 9 to that night, and MailPoint only shows what it had published by then.

Deliver:
- The working integration, reusing or improving the shared components where it makes sense.
- Matching that uses AI where it adds value, with each staged check carrying a suggested contact, a confidence tier and a short reviewer-facing reason.
- A match-quality report against `docs/matching_sample_labels.csv` (`NEW` = a new donor; a value like `10003|10427` means the CRM has a duplicate and either contact is correct). We'll also score your output against labels you haven't seen.
- Optional: a small UI (React or anything else). The SOW makes Virtuous's import batch screen the place staff review matches, so a custom review app is out of scope for the customer. Build something only if you think it earns its time, for example a tool for you to inspect match quality or demo it, and tell us why.

If the SOW leaves a question open, make a reasonable decision, write down the assumption, and note what you'd ask the customer.

## Part 3: Wrap-up notes

Add `NOTES.md` at the repo root (about a page; bullets are fine) covering:
- What you finished, what you didn't, and why.
- A short note to Dana (the controller) explaining what went wrong and what you changed, in plain language.
- One piece of product feedback for Virtuous based on what you saw.
- How you used AI: what you gave it (specs, prompts, context files) and one place it got something wrong and how you caught it.
- **Time spent on each part.** Be honest; it helps us calibrate the assessment.

We'll cover what you'd reuse for the next customer, and what you'd ask Harbor Light, in the panel.

## Questions

Email us if something is blocking you. We'll answer during business hours. If you'd rather not wait, make an assumption and write it down; that's a perfectly good answer.

## Submitting

Send a zip of the `harbor_light` folder (without `.venv` or `state/`), or a link to a private Git repository. If you use Git, commit as you go; we enjoy reading the history.

Before you submit, run `python run.py reset --empty` followed by `python run.py caging` (the nightly default) so the staged import batches reflect your final code, then include `state/mock_systems.db` in the zip. This is the one file from `state/` we need.

Free LLM tiers have small daily quotas. `reset` wipes `state/`, so if you cache LLM answers, keep the cache somewhere else so the final run doesn't spend your quota again. If you run out of quota, submit anyway and tell us in NOTES.md.
