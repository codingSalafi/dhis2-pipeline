# DHIS2 child vaccination pipeline: coverage and data trust

A small end-to-end data pipeline that takes child vaccination reports from
[DHIS2](https://dhis2.org), the health information system used by ministries of health
in many countries, and answers a district health officer's two questions:

1. **Where are children being missed?**
2. **Can I trust these numbers?**

Most dashboards answer the first. This one also scores how far each clinic's reports can be
trusted, and turns that into a list of clinics to call.

> **Demo data only.** All numbers come from the public DHIS2 demo server (Sierra Leone sample
> data, 2025). They are not real results and contain known mistakes.

![The Superset dashboard](docs/dashboard.jpg)

## How it works

```
DHIS2 Web API ──► Python extract ──► Postgres (raw) ──► dbt (staging ► marts) ──► Superset
                  JSON files          unchanged copy     clean, tested tables      dashboard
```

| Step | Tool | What happens |
| --- | --- | --- |
| Extract | Python ([dhis2_client.py](dhis2_client.py), [explore.py](explore.py), [extract_monthly.py](extract_monthly.py)) | Read-only calls to the DHIS2 Web API: places, forms, indicators, yearly district coverage, and monthly figures for every clinic |
| Load | Python + Postgres ([load.py](load.py), [sql/](sql)) | Copies the JSON into `raw` tables unchanged, in one transaction. Safe to run again: it upserts on what + where + when |
| Transform | dbt ([dbt/](dbt)) | Staging views tidy each raw table. Mart tables join IDs to names, add reporting rates and score data quality. 54 models and tests |
| Show | Superset ([superset/build_dashboard.py](superset/build_dashboard.py)) | Builds the dashboard through Superset's API, using a read-only database login |

## The trust score

Every clinic gets one score per year, out of 100, from its own monthly reports
([fct_facility_quality.sql](dbt/models/marts/fct_facility_quality.sql)):

| Check | Points |
| --- | --- |
| Forms have dose numbers on them | 40 |
| Forms arrived | 30 |
| No month far above the clinic's own median (5x and 50+ doses) | 15 |
| No more Penta 3 than Penta 1 doses over the year | 15 |

- **High** is 80+, **Medium** 50–79, **Low** under 50.
- A clinic that fails either of the last two checks is capped at **Medium**.
- A clinic with no dose numbers at all gets **No numbers** instead of a low score: missing
  data and wrong data are different problems.
- The weights are a judgement call, not an official standard. They live in
  [dbt_project.yml](dbt/dbt_project.yml), and a test fails if they stop adding up to 100.

A high score means the reports are complete and internally consistent. It cannot prove the
doses were given.

## What the data showed

- **Forms arrive without numbers.** Of 11,565 Child Health forms received in 2025, about 4 in 5
  carried none of the four doses checked. Only 233 of 1,153 clinics can be scored.
- **The reporting rate hides this.** In Kambia, 91% of forms arrived, but only 8 of 62 clinics
  reported doses, so its 12.5% measles coverage rests on 8 clinics.
- **Some numbers look wrong.** One clinic usually reports about 12 measles doses a month and
  reported 616 in one month. 56 clinics have numbers that need checking.

## Ask the data in plain English

A health officer should not need SQL to ask *"Which clinics in Bo sent forms with no numbers?"*.
The assistant in [assistant/](assistant) takes a question, lets an AI model query the clean
tables, and answers in plain English, **showing every query it ran** so the answer can be checked.

![The chat page answering a question about Kambia, with the query it ran](docs/assistant.png)

It works with **Claude, OpenAI or Kimi (Moonshot)**, using your own API key. The model is the
replaceable part; the safety rules and the tests below stay the same whichever model answers.

**Guardrails.** In health data, a confident wrong number is worse than no answer.
- The model has one tool, `run_sql`. Code rejects anything but a single `SELECT`
  ([assistant/db.py](assistant/db.py)).
- Behind that, the assistant has its own Postgres login that can only read the `marts` tables,
  in read-only transactions, with a 5-second limit per query ([assistant/reader.sql](assistant/reader.sql)).
  A test hides a `DELETE` inside a `WITH` to prove Postgres refuses it even when the first check is fooled.
- At most 200 rows per query and 8 queries per question.
- The model must answer only from query results, and say *"I can't answer that from this data"*
  for questions the tables cannot answer (deaths, stock, other years) or requests to change data.
- API keys come from `.env` or the page, are used for one request, and are never saved or logged.

**Evaluation.** [assistant/evals/golden.json](assistant/evals/golden.json) holds 30 test questions:
22 with a right answer worked out by its own SQL (so the test stays correct when data is refreshed),
and 8 the assistant must decline, including a prompt-injection attempt. `eval` runs them all and
records accuracy, time, tokens and cost per model in [assistant/evals/results/](assistant/evals/results).
The guardrail tests in [tests/](tests) need no model and cost nothing.

| Model | Correct | Declined when it should | Time per question | Cost for all 30 |
| --- | --- | --- | --- | --- |
| Kimi K3.1 Pro (21 Dec 2026) | 30 / 30 | 8 / 8 | 12.9 s | $0.26 |

A perfect score on 30 questions shows the setup works; it does not prove the model is never
wrong. Harder questions (several steps, comparisons across months) are the next thing to add.

## Running it

Built on Windows with WSL (Ubuntu 24.04). Postgres 16, dbt and Superset run in Ubuntu;
the extract runs anywhere with Python 3.12.

```bash
# 1. Extract (needs a DHIS2 demo login in .env, see .env.example)
uv run python explore.py
uv run python extract_monthly.py 2025

# 2. Load into a private Postgres (local socket only, no password)
bash db.sh start
python load.py                      # with requirements-ubuntu.txt installed

# 3. Transform and test
bash dbt.sh build

# 4. Dashboard at http://localhost:8088
bash superset.sh install            # once
bash superset.sh start
bash superset.sh build

# 5. Ask the data (put your API key in .env first, see .env.example)
bash assistant.sh setup             # once: packages and the read-only login
bash assistant.sh models --provider kimi        # see which models your key can use
bash assistant.sh ask "How many clinics have a High trust label?" --provider kimi
bash assistant.sh serve             # chat page at http://localhost:8090
bash assistant.sh eval --provider kimi          # score it on the 30 test questions
~/.local/share/dhis2-pipeline/venv/bin/python tests/test_assistant_guards.py   # free guardrail tests
```

## Decisions worth noting

- **ELT, raw kept unchanged.** Cleaning happens in dbt, so every rule is versioned, tested and
  can be re-run against the original data.
- **Read-only everywhere.** The extractor only reads from DHIS2. Superset gets its own Postgres
  role that can read the marts and nothing else; dbt renews its grants on every build.
- **Dashboard as code.** The whole dashboard is rebuilt by one script, so it is reproducible
  and reviewable.
- **Pinned versions.** dbt Core 1.12.8, and Superset 6.1.0 with Apache's own tested
  dependency list ([superset/constraints.txt](superset/constraints.txt)).

## Not done yet

- Eval scores for Claude and OpenAI next to Kimi, and harder test questions
- Scheduling (cron or Airflow) so it refreshes by itself
- Comparing reports with independent sources such as stock records or surveys
- More forms and indicators beyond Child Health
