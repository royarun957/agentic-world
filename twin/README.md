# Digital Twin

A personal AI chatbot that answers questions about Arunendu Roy's career, experience, and skills. It uses Gemini through its OpenAI-compatible API, a Gradio interface, and optional Pushover notifications for contact requests and unanswered questions.

## Features

- Answers professional questions using a LinkedIn profile and personal summary
- Checks each reply for respectful tone and support from its sources before displaying it
- Records visitor contact details through tool calling
- Reports questions it cannot answer through Pushover
- Includes a responsive profile-and-chat layout with starter prompts
- Supports light and dark mode

## Requirements

- Python 3.12 or newer
- A Google AI API key
- Optional Pushover credentials for notifications

## Setup

From the repository root, install the dependencies:

```bash
uv sync
```

Create a `.env` file in the repository root:

```env
GOOGLE_API_KEY=your_google_api_key
PUSHOVER_USER=your_pushover_user_key
PUSHOVER_TOKEN=your_pushover_application_token
```

`PUSHOVER_USER` and `PUSHOVER_TOKEN` are only needed for contact and unanswered-question notifications. Never commit the `.env` file.

## Run

From the repository root:

```bash
cd twin
uv run python app.py
```

Open the URL displayed in the terminal, usually:

```text
http://127.0.0.1:7860
```

Stop the server with `Ctrl+C`.

## Deploy on Render

Create a Python Web Service with **Root Directory** `twin`, **Build Command**
`pip install -r requirements.txt`, and **Start Command** `python app.py`. Set
`GOOGLE_API_KEY` in the service's environment. Render supplies `PORT`; Twin
automatically binds to `0.0.0.0` on that port. Without `PORT`, Twin uses Gradio's
local server settings.

## Live reply quality check

After Twin drafts a reply, a separate Gemini call checks two criteria: **respectful** tone and
**grounded** factual claims. The judge uses `linkedin.pdf` and `summary.txt` for career facts, and
actual tool outcomes for claims such as “your contact request was sent.” A polite “I don’t know”
can pass; invented roles, achievements, or dates cannot.
The judge doesn't receive the visitor's messages or earlier replies. Twin still uses the
conversation history to draft replies; the judge does not score relevance to the question.

The reply is shown only if both checks pass. If either fails or the judge is unavailable, the
visitor sees a neutral fallback. This adds one model call per nonempty draft. The judge reviews the
final text, not the tool calls, so it doesn't undo actions already taken.
Set `TWIN_JUDGE_MODEL` in `.env` to select a different Gemini judge model with structured output
support. It defaults to the same model as the chatbot, in a separate call.

For transient API failures such as Gemini returning `503 UNAVAILABLE`, Twin retries the model request
with backoff: up to four retries for drafting and two for judging. Retries do not rerun notification
tools. If drafting still returns 503, Twin shows a temporary-busy message; if the judge is still
unavailable, it withholds the draft and shows the normal fallback.

## LangSmith observability

Set these in the repository `.env` and restart Twin:

```env
TWIN_LANGSMITH_API_KEY=your_twin_langsmith_key
TWIN_LANGSMITH_AGENT_ID=twin
```

In LangSmith, look for **Twin chat** traces under agent `twin` in the **Local** environment.
Twin records the current message, chat history, final reply, and fallback status. Child spans
record the full inputs and outputs of the draft model, notification tools, and judge, including
system prompts, profile evidence, unshown drafts, tool arguments and results, verdicts, and errors.
Trace payloads are not filtered, so they can include visitor contact details.

Both variables are required to enable tracing. Optionally set
`TWIN_LANGSMITH_AGENT_ENVIRONMENT` to change the environment or `TWIN_LANGSMITH_ENDPOINT` to use
a different LangSmith API endpoint from the shared `LANGSMITH_ENDPOINT`.

## Tests

From the repository root, run the tests without model calls, notifications, or trace uploads:

```bash
uv run python -m unittest discover -s twin/tests -p 'test_launch.py'
uv run python -m unittest discover -s twin/tests -p 'test_reply_judge.py'
```

## EvalBus regression suite

The [EvalBus](https://github.com/royarun957/evalbus) suite in `twin/evals/` checks
Twin's profile answers, AI identity, follow-up context, contact flow (including a
failed notification), honest uncertainty, and off-topic redirection. Each case
scores one visitor-facing reply; follow-up cases supply a fixed conversation
history. Deterministic checks cover fallback replies and tool calls and arguments.
A separate Gemini judge checks the reply against the case rubric and profile evidence.

From the repository root, with `GOOGLE_API_KEY` set in `.env`:

```bash
uv run --with-requirements twin/requirements.txt evalbus validate twin/evals/evalbus.yaml
uv run --with-requirements twin/requirements.txt evalbus run twin/evals/evalbus.yaml
```

`validate` makes no model calls. `run` calls Gemini for Twin and for scoring, but
simulates Pushover and disables Twin's LangSmith tracing. Reports are saved locally
under `twin/evals/results/`; the command exits nonzero if any case fails. Append
`--case contact-record-email` to run a single case or `--no-save` to skip reports.
Set `TWIN_EVAL_JUDGE_MODEL` to change only the EvalBus judge model.

To test the EvalBus adapter without making model calls:

```bash
uv run --with-requirements twin/requirements.txt python -m unittest discover -s twin/evals/tests
```

The existing DeepEval and Phoenix scripts in `twin/tests/` are separate live evals.

## Customize

- Replace `linkedin.pdf` with your exported LinkedIn profile.
- Update `summary.txt` with a short personal introduction.
- Edit the behavior and guardrails in `context.py`.
- Change the model in `app.py`.
- Adjust the layout, starter prompts, and theme in `ui.py`.
- Modify notification tools in `tools.py`.

Restart the app after changing the profile, summary, prompt, or interface.

## Project Structure

```text
twin/
├── app.py           # Gradio app and chat flow
├── context.py       # Profile loading and system prompt
├── judge.py         # Live tone and factual grounding checks
├── model_client.py  # Shared Gemini client
├── observability.py # LangSmith configuration and routing
├── tools.py         # Contact and unanswered-question tools
├── ui.py            # Gradio layout, theme, and starter prompts
├── summary.txt      # Personal summary
├── linkedin.pdf     # LinkedIn profile used as context
└── requirements.txt # Twin and EvalBus Python dependencies
```

## Alternative Installation

Without `uv`, create a virtual environment and install the local requirements:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r twin/requirements.txt
cd twin
python app.py
```
