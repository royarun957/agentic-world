# Incident Leveling Assistant

A retrieval-augmented generation (RAG) chatbot that answers questions about incident severity and escalation. It searches a knowledge base of public severity frameworks and synthetic company incident policies, then answers with OpenAI and lists the documents it drew from.

## How it works

1. **Ingest** (`ingester.py`): loads the markdown files in `knowledgebase/`, splits them into chunks with the configured strategy, embeds them, and stores them in a local Chroma database (`vector_db/`).
2. **Retrieve** (`ingester.retrieve`): embeds the question and searches the vector store. For the `parent_child` strategy, hits on small chunks are swapped for their full parent section.
3. **Answer** (`answer.py`):
   - Rewrites the question using the chat history so it makes sense on its own.
   - Retrieves for both the original and the rewritten question, and merges the results.
   - Reranks the merged chunks with an LLM.
   - Answers from the reranked context with `gpt-4o-mini`.
4. **Chat UI** (`app.py`): a Gradio chat that shows the answer and the sources, most relevant first.

## Project layout

```
rag_incident_leveling/
├── knowledgebase/        # 30 markdown source documents
├── vector_db/            # Chroma database (generated)
├── parent_store.json     # parent sections (generated, parent_child strategy only)
├── src/
│   ├── config.yaml       # all settings
│   ├── common.py         # paths, config loading, embeddings shared by ingest and answer
│   ├── chunker.py        # chunking strategies and the strategy registry
│   ├── ingester.py       # load, chunk, embed, store, and retrieve
│   ├── answer.py         # query rewrite, retrieval, rerank, answer
│   └── app.py            # Gradio chat app
└── tests/
    ├── scenarios.jsonl           # 34 evaluation scenarios
    ├── test_runner.py            # scenario model and loader
    ├── evals.py                  # entry point: runs one or all scenarios and prints a summary
    ├── retrieval_eval.py         # retrieval metrics (MRR, nDCG, keyword coverage)
    ├── answer_eval_openevals.py  # answer-quality judges using LangChain openevals
    ├── answer_eval_deepeval.py   # answer-quality judges using DeepEval
    └── eval_types.py             # result type shared by both judge backends
```

## Setup

Requirements: Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

From the repository root, install the dependencies:

```bash
uv sync
```

Create a `.env` file in the repository root:

```env
OPENAI_API_KEY=your_openai_api_key
```

An OpenAI key is needed for answering, query rewriting and reranking, even when embeddings run locally. Never commit the `.env` file.

## Run

Run these from the repository root.

Build the vector store. Do this once, and again after any config change below:

```bash
uv run rag_incident_leveling/src/ingester.py
```

Start the chat app, which opens at http://127.0.0.1:7860:

```bash
uv run rag_incident_leveling/src/app.py
```

To ask a single question without the UI, run `answer.py`. It answers the example question at the bottom of the file:

```bash
uv run rag_incident_leveling/src/answer.py
```

## Configuration

Everything is set in `src/config.yaml`.

| Key | Purpose |
|---|---|
| `model` | OpenAI chat model used for rewriting, reranking and answering |
| `embedding_family` | `huggingface` (local `all-MiniLM-L6-v2`) or `openai` (`text-embedding-3-small`) |
| `text_embedding_model` | the model name for each embedding family |
| `chunking_strategy` | how documents are split (see below) |
| `child_chunk_size`, `child_chunk_overlap` | chunk size for `parent_child` children |
| `default_chunk_size`, `default_chunk_overlap` | chunk size for the `recursive` strategy |
| `retrieval_k` | how many results to retrieve per query |

### Chunking strategies

| Strategy | What it does | Retrieval returns |
|---|---|---|
| `parent_child` | Splits by markdown headers into parents, then into small child chunks. Children are searched. | the full parent section |
| `recursive` | Splits by size, preferring paragraph and sentence boundaries. | the chunk |
| `markdown_header` | One chunk per `#` or `##` section. No size cap. | the chunk |
| `sentence_transformers` | Splits by tokens using the MiniLM tokenizer. | the chunk |

To add a strategy, write a function that takes `(documents, config)` and returns `(parent_store_or_None, chunks)`, then register it in `STRATEGIES` in `chunker.py`.

### Changing settings

The stored vectors depend on `embedding_family` and `chunking_strategy`. After changing either, re-run `ingester.py`. Otherwise queries run against the old index. If you switch embedding families, queries must use the same family as the ingester, because vectors from different models are not comparable.

## Knowledge base

The `knowledgebase/` folder holds two kinds of documents:

- **`*_SOURCE_DATA.md`**: summaries of public severity and escalation frameworks (Google SRE, Atlassian, PagerDuty, GitLab, AWS, Google Cloud, Azure, Datadog, ServiceNow, MIT Open Learning).
- **`*_synthetic_incident_policy.md`**: invented incident policies for 20 fictional companies, used to test retrieval across many similar documents.

To add documents, put `.md` files in `knowledgebase/` and re-run the ingester. Each document's file name (without `.md`) is stored as its `doc_type` and shown as its source in the chat.

## Evaluation

`tests/evals.py` measures retrieval and answer quality against the scenarios in `tests/scenarios.jsonl`. Each evaluation calls OpenAI (the RAG pipeline plus the judges), so it costs a little. Run it from the `rag_incident_leveling` directory, after building the vector store.

```bash
cd rag_incident_leveling
uv run tests/evals.py 0                          # one scenario in detail (0-based row number)
uv run tests/evals.py                            # all scenarios, then a summary
uv run tests/evals.py --workers 5                # all scenarios, 5 at a time
uv run tests/evals.py --backend deepeval         # use DeepEval instead of openevals
uv run tests/evals.py --backend both --limit 10  # both judges, first 10 scenarios only
```

| Option | Meaning |
|---|---|
| `test_number` | Evaluate that one scenario and print the scores and the judges' explanations. Leave it out to run every scenario. |
| `--backend` | `openevals` (default), `deepeval`, or `both`. The answer is generated once and scored by each chosen backend. |
| `--limit N` | When running all scenarios, only run the first N. |
| `--workers N` | When running all scenarios, evaluate N at a time (default 1, which is sequential). |

### Scenarios

Each line of `scenarios.jsonl` is one JSON object:

| Field | Meaning |
|---|---|
| `id` | Scenario name, such as `classify-03` |
| `category` | `numeric_classification`, `fact_lookup`, `overrides_and_escalation`, `public_frameworks`, `multi_turn`, `unanswerable`, `out_of_scope`, `disclaimer` or `ambiguous` |
| `question` | What the user asks |
| `history` | Earlier chat turns, for multi-turn scenarios (otherwise empty) |
| `expected_answer` | The reference answer the judges compare against |
| `must_contain` | Keywords that must appear in the retrieved context |

### What is measured

- **Retrieval** (`retrieval_eval.py`): MRR, nDCG and keyword coverage, based on whether the `must_contain` keywords show up in the retrieved sections.
- **Answer quality** (one set of judges per backend, scored 0-1 with a pass flag):

| Concern | openevals | DeepEval |
|---|---|---|
| Correct against the reference | `correctness` | `correctness` |
| Covers the whole reference | `completeness` | `completeness` |
| Answers the question asked | `helpfulness` | `answer_relevancy` |
| Supported by the retrieved context | `groundedness` | `faithfulness` |
| Retrieved context is relevant | `retrieval_relevance` | `contextual_relevancy` |

### The summary

Running all scenarios prints progress lines as they finish, then one final summary: the overall pass count, a pass table by category, the retrieval means, a pass-rate and mean-score table per backend metric, the scenarios that did not pass (with the question and failing metrics), and any that errored.

A scenario counts as passed when every `must_contain` keyword was retrieved and `correctness` and `completeness` passed on every chosen backend. The other metrics appear in the tables but do not decide pass or fail. The set is `GATING_METRICS` in `evals.py`.

### Notes

- Results vary slightly between runs, because the query rewrite and the judges are LLMs.
- The retrieval metrics and the answer are produced by two separate runs of the pipeline, so they can differ for the same scenario.
- Concurrent runs call OpenAI more heavily. If you see rate-limit (429) errors, lower `--workers`. A failed scenario is listed under "errored" and the run continues, but it is not retried.
- Concurrent runs have been tested with `--backend openevals` only. `deepeval` and `both` have not been run with `--workers` above 1.
- Do not run `ingester.py` while an evaluation is running.

## Troubleshooting

- **Retrieval returns nothing or errors:** run `ingester.py` first. The app needs `vector_db/` to exist.
- **Answers look stale after a config change:** re-run `ingester.py`.
- **Authentication errors:** check that `OPENAI_API_KEY` is set in the root `.env`.
- **Slow first start:** the local embedding model loads on startup. The HF Hub warning about unauthenticated requests is harmless.
- **`evals.py` says `invalid int value` or `test_number` is required:** put the scenario number first and write the flag without a space, as in `uv run tests/evals.py 0 --backend deepeval`. To run every scenario, leave the number out entirely.
- **Many scenarios fail with 429 errors in a concurrent run:** lower `--workers`.
