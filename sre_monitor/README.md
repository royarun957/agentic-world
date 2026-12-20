# SRE Monitor

SRE Monitor is an agentic incident-intelligence product built with LangGraph. It watches SaaS status pages,
detects newly reported or escalating incidents, evaluates severity and global impact, and sends actionable
alerts containing a concise summary and the original incident link.

It also produces a daily Markdown review of incidents and available postmortems from the previous 24 hours,
while a local web dashboard shows operational status and lets on-call reviewers act on held alerts.

Created by [Arunendu Roy](https://www.linkedin.com/in/arunenduroy/).

## Product capabilities

- Continuously polls multiple SaaS status pages without using an LLM for routine checks.
- Detects new incidents and severity escalations while preventing duplicate alerts.
- Classifies incidents as SEV1–SEV4 and identifies possible global impact.
- Independently corroborates SEV1/SEV2 impact using recent Reddit and web results from Serper.
- Sends formatted HTML email alerts with summaries, affected components, evidence and source links.
- Sends Pushover notifications for SEV1 and SEV2; SEV1 uses high priority.
- Generates and emails a daily Markdown incident/postmortem report.
- Stores operational state, activity and notification history in SQLite.
- Exposes a live dashboard and JSON API, with local controls for human review.
- Sends LangGraph, model and tool traces to LangSmith, and to Langfuse when its keys are set.

The default configuration monitors GitHub, Cloudflare, Zscaler, OpenAI and Zoom. Services can be added or
removed in `config.yaml`.

## Agent workflow

Every specialist returns control to the Orchestrator through a LangGraph `Command`. Guardrails ensure that
required stages cannot be skipped.

1. **Orchestrator** selects the next required specialist.
2. **Status Watcher** confirms whether a status-page entry represents a customer-impacting incident.
3. **Triage** assigns severity, priority and preliminary global-impact status.
4. **Impact Verifier** runs for SEV1/SEV2 incidents and judges independent Serper evidence. Reddit alone is
   never treated as proof of global impact.
5. **Human Review** holds open incidents with a proposed global scope that lacks independent support.
6. **Notifier** sends routine or priority email and push notifications for incidents not held for review.
7. **Postmortem Analyst** handles the separate daily review workflow and writes
   `reports/postmortem-<date>.md`.

The selected model is shared by every agent in a run. Models are called only when an incident is new,
escalated, or undergoing the scheduled daily review.

## Project layout

- `backend/engine.py` — polling scheduler and command-line entry point.
- `backend/agents.py` — LangGraph agents, handoffs and workflow guardrails.
- `backend/tracing.py` — LangSmith setup from `config.yaml`, DeepEval and Langfuse trace callbacks, run names
  and tags.
- `backend/watcher_evaluation.py` — background faithfulness grades for live Watcher reports.
- `backend/review.py` — persistent human review and the approval CLI.
- `backend/sources.py` — Statuspage, RSS and Zscaler data collection.
- `backend/serper.py` — independent outage-evidence search.
- `backend/emailer.py` — SMTP email and Pushover delivery.
- `backend/api.py` and `backend/dashboard.html` — dashboard, monitor data API, and local review controls.
- `backend/store.py` — SQLite persistence in `data/monitor.db`.
- `backend/prompts.py` — all agent prompts.
- `config.yaml` — services, model, schedule, verification, tracing and recipients.

## Configuration

Run `uv sync` from the repository root, then create or update the repository-level `.env`:

```dotenv
# Choose the key required by llm.provider in config.yaml
OPENAI_API_KEY=...
GOOGLE_API_KEY=...

# Independent evidence search for SEV1/SEV2
SERPER_API_KEY=...

# SMTP email delivery (Gmail requires a 16-character app password)
EMAIL_ADDRESS=you@example.com
EMAIL_SMTP_SERVER=smtp.gmail.com
EMAIL_APP_PASSWORD=...

# Optional SEV1/SEV2 push notifications
PUSHOVER_USER=...
PUSHOVER_TOKEN=...

# Optional LangSmith tracing
LANGSMITH_API_KEY=...

# Optional Langfuse tracing (Langfuse project settings -> API Keys)
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com

# Optional PEM trust bundle for networks that intercept TLS
CA_BUNDLE=/path/to/ca-bundle.pem
```

`CA_BUNDLE` is ignored if it is unset or does not point to a file. It does not override explicit
`SSL_CERT_FILE` or `REQUESTS_CA_BUNDLE` settings.

Langfuse tracing runs when both Langfuse keys are present and `tracing.langfuse` is `true` in `config.yaml`. Each workflow run becomes one trace
named `SRE Monitor - Incident Alert` or `SRE Monitor - Daily Review`, tagged with the mode and the model, with
every agent, model call and tool call nested inside it.

Do not commit `.env`; it is ignored by Git.

Edit `config.yaml` to control:

- `llm.provider`: `openai` or `gemini`. Override one run with `SRE_LLM_PROVIDER=openai`.
- `llm.reasoning_effort`: reasoning effort for the OpenAI model (`none`, `low`, `medium`, `high`); remove it to use
  the model's default.
- `monitor.poll_interval_minutes`: status-page polling frequency.
- `monitor.daily_review_hour`: local hour for the daily review.
- `verification.severities`: severities requiring independent verification.
- `email.recipients` and `email.priority_recipients`: alert destinations.
- `services`: monitored status pages and source adapters.
- `tracing.enabled` and `tracing.project`: LangSmith tracing.
- `tracing.langfuse`: Langfuse tracing (also needs the Langfuse keys in `.env`).

Statuspage services use their JSON API, with RSS as a fallback. Zscaler uses its Trust Portal incident API.
Each SEV1/SEV2 verification consumes two Serper searches; lower severities consume none.

## Run

From `sre_monitor`, start the engine and dashboard in separate terminals:

```bash
uv run -m backend.engine
uv run uvicorn backend.api:app --port 8100
```

Open http://localhost:8100 to view current service health, active and recent incidents, agent activity,
notification history, generated reports, and pending human reviews.

Useful one-off commands:

```bash
uv run -m backend.engine --once
uv run -m backend.engine --daily-now
uv run -m backend.engine --once --dry-run
```

`--dry-run` writes email and push previews to `data/outbox` instead of sending them.

## Human review

With `human_review.enabled: true`, an open incident with proposed global impact and no independent
global evidence pauses before email or push. SEV1 incidents with a vendor-reported `critical` impact
bypass review. Routine and independently corroborated alerts from the same poll still go out.
Watcher faithfulness scores and the daily review do not participate in this gate.

In the [local dashboard](http://localhost:8100), open **Human review**. Read the vendor updates, Watcher
summary, proposed severity and scope, and verification evidence. Choose **Approve**, **Edit and approve**,
or **Suppress**, enter a reason, and apply the decision. **Recent human decisions** retains the action,
reason, classification changes and delivery result after the alert leaves the queue. The active incident
card also shows the latest matching decision; a dry-run edit is displayed separately from the original triage.
Submission is restricted to the dashboard's local origin; there is no remote review authentication.

The CLI can also list pending reviews and apply decisions using the returned `review_id`:

```bash
uv run -m backend.review list
uv run -m backend.review approve REVIEW_ID --reason "Vendor confirms global impact"
uv run -m backend.review edit REVIEW_ID --scope regional --severity SEV3 --reason "Only São Paulo affected"
uv run -m backend.review suppress REVIEW_ID --reason "Duplicate alert"
```

The list includes the vendor updates, proposed severity and scope, and verification evidence. An edit
can change severity, scope, or both. When scope changes, the review reason replaces the Watcher summary
in the notification. Approving or editing resumes that incident alone; suppressing sends
nothing. If the latest poll shows it closed or its vendor impact changed, the old review cannot send an
alert. Reviews survive process restarts in `data/reviews.sqlite` and keep the original dry-run setting,
so approving a dry-run review only creates previews.

To try the review UI without polling vendors, seed the São Paulo case from
`tests/fixtures/human_review_demo.json`:

```bash
uv run -m backend.review --seed-demo
```

The command reuses a pending demo review, or queues a fresh one if the last was decided. Seeding does
not call a model or send notifications. The review is always a dry run. Test it before the next
real poll removes the unconfigured demo service, or rerun the flag to restore it.

## Live Watcher faithfulness

When `llm_as_judge.enabled` is `true`, a separate judge (`llm_as_judge.llm`) compares each
live Watcher `summary` and `affected` list against the matching vendor entry. A score of `1` means the
claims are supported; `0` flags an unsupported or misleading claim, such as turning “Tokyo only” into
“worldwide.” Deterministic fallback reports are not graded. The score does not assess incident
classification or change triage or notifications.

Open the original **SRE Monitor - Incident Alert** trace in LangSmith or Langfuse and look for
`watcher_faithfulness`, with the incident key and judge's reason. The judge runs only if there is an
enabled workflow trace to score, including for live `--dry-run` polls. Grades time out after
`llm_as_judge.timeout_seconds`; `--once` and `--daily-now` allow pending grades to finish within
that budget after alert handling. The offline dataset runner is unchanged.

## Evaluation datasets

`tests/datasets/status_watcher.jsonl` has 25 synthetic examples covering real incidents, maintenance,
tests, notices and recovery. `tests/datasets/triage.jsonl` has 25 covering SEV1–SEV4, regional versus global
impact, notification priority and escalations.

Each scenario has one correct reference. `PASS` means the incident key and every expected field match.
`FAIL` means at least one field differs or is missing, and `ERROR` means the run couldn't produce a result.
Failures and errors exit nonzero. Exact-match accuracy does not score free text. Wrong predictions are tested
separately in unit tests, without changing the scenario labels.

The runner always evaluates both datasets. Choose the model and where to send results in `sre_monitor/config.yaml`:

```yaml
evaluation:
  tracing: local                  # local | langsmith | langfuse
  llm:
    provider: openai
    openai_model: gpt-5.4-mini
  rationale_judge:
    provider: gemini
    gemini_model: gemini-3.5-flash-lite
```

`evaluation.llm` selects the model being tested, independently of the top-level workflow `llm` settings.
It accepts the same keys, including `gemini_model` for Gemini and optional `reasoning_effort` for OpenAI.
Omit the entire `evaluation.llm` block to use the workflow model. `evaluation.rationale_judge` enables
DeepEval Answer Relevancy for the generated Triage rationale only. It scores how relevant the rationale is
to the incident and triage question (0–1), not whether its claims are correct. It does not change scenario
accuracy or pass/fail. Remove the judge block to skip these extra model calls. Judge errors leave the
relevancy score blank and are reported separately.

From the repository root, run the same command for any backend:

```bash
uv run -m sre_monitor.tests.scenario_eval
```

The runner calls the configured chat model with the production prompts. It doesn't poll status pages,
write to the monitor database, or send notifications.

`local` prints a summary without uploading anything. Selecting `langsmith` or `langfuse` also syncs
both datasets and records one experiment per dataset, with `accuracy` (exact-match), `scenario_status`,
and `rationale_relevancy` for scored Triage rationales. Find the datasets as `sre-monitor-status-watcher`
and `sre-monitor-triage`. Remote modes use the
same credentials as workflow tracing, but `evaluation.tracing` controls experiment uploads independently
of the top-level `tracing` section. Reruns update matching scenario IDs without deleting remote examples or runs.

To check the datasets, scoring and publisher adapters without calling a model or uploading data:

```bash
uv run python -m unittest sre_monitor.tests.test_scenario_datasets sre_monitor.tests.test_scenario_publish
```

## Runtime behavior

A healthy poll with no changes is intentionally silent. Agent logs and LangSmith/Langfuse traces appear only when a
new/escalated incident triggers the workflow, when a source fails, or when the daily review runs. The dashboard's
last-poll timestamp confirms that background monitoring is active.

Generated runtime data is kept out of Git:

- `data/monitor.db` — service, incident, activity and notification state.
- `data/outbox/` — dry-run previews.
- `reports/` — daily Markdown reviews.
