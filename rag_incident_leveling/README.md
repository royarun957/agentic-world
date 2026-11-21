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
└── src/
    ├── config.yaml       # all settings
    ├── common.py         # paths, config loading, embeddings shared by ingest and answer
    ├── chunker.py        # chunking strategies and the strategy registry
    ├── ingester.py       # load, chunk, embed, store, and retrieve
    ├── answer.py         # query rewrite, retrieval, rerank, answer
    └── app.py            # Gradio chat app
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

## Troubleshooting

- **Retrieval returns nothing or errors:** run `ingester.py` first. The app needs `vector_db/` to exist.
- **Answers look stale after a config change:** re-run `ingester.py`.
- **Authentication errors:** check that `OPENAI_API_KEY` is set in the root `.env`.
- **Slow first start:** the local embedding model loads on startup. The HF Hub warning about unauthenticated requests is harmless.
