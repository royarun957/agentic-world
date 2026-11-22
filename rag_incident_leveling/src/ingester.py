import json
import threading
from langchain_core.documents import Document
from pathlib import Path
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_chroma import Chroma

try:  # run as `python src/ingester.py` or imported as part of a package
    from chunker import chunk_documents
    from common import CHILD_COLLECTION, DB_NAME, KNOWLEDGE_BASE, PARENT_STORE, config, embeddings
except ImportError:
    from .chunker import chunk_documents
    from .common import CHILD_COLLECTION, DB_NAME, KNOWLEDGE_BASE, PARENT_STORE, config, embeddings


def fetch_documents():
    loader = DirectoryLoader(
        KNOWLEDGE_BASE, glob="**/*.md", loader_cls=TextLoader, loader_kwargs={"encoding": "utf-8"}
    )
    documents = loader.load()
    for doc in documents:
        doc.metadata["doc_type"] = Path(doc.metadata["source"]).stem
    return documents


def create_vector_store(documents):
    """Chunk with the configured strategy and embed the chunks into Chroma.

    Strategies that use parents also write them to the parent store; flat strategies
    remove any stale parent store so retrieval can't pick up old parents.
    """
    model_name = getattr(embeddings, "model_name", None) or getattr(embeddings, "model", "unknown")
    print(f"Using embedding: {type(embeddings).__name__} ({model_name})")
    print(f"Using chunking strategy: {config['chunking_strategy']}")

    parent_store, chunks = chunk_documents(documents, config)
    if parent_store is not None:
        Path(PARENT_STORE).write_text(json.dumps(parent_store))
    else:
        Path(PARENT_STORE).unlink(missing_ok=True)

    Chroma(
        collection_name=CHILD_COLLECTION, persist_directory=DB_NAME, embedding_function=embeddings
    ).delete_collection()
    vectorstore = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        collection_name=CHILD_COLLECTION,
        persist_directory=DB_NAME,
    )
    parents = f"{len(parent_store):,} parents, " if parent_store is not None else ""
    print(f"{parents}{vectorstore._collection.count():,} chunk vectors")
    return vectorstore


_open_lock = threading.Lock()


def _open_vectorstore():
    """Open the Chroma collection, one thread at a time.

    Opening a client is where concurrent threads race (Chroma's first-time setup for a path
    is not thread-safe), so this is serialised. Searches on the opened store run in parallel.
    Opening on every call, rather than caching, means a re-ingest is picked up without a restart.
    """
    with _open_lock:
        return Chroma(
            collection_name=CHILD_COLLECTION,
            persist_directory=DB_NAME,
            embedding_function=embeddings,
        )


def retrieve(query: str, k: int = 4, fetch_k: int = 12):
    """Search the vector store and return up to k results, best first.

    Chunks with a parent_id are swapped for their (de-duplicated) parent section;
    chunks without one (flat strategies) are returned as they are.
    """
    vectorstore = _open_vectorstore()
    parent_path = Path(PARENT_STORE)
    parent_store = json.loads(parent_path.read_text()) if parent_path.exists() else {}

    results, seen = [], set()
    for chunk in vectorstore.similarity_search(query, k=fetch_k):
        parent_id = chunk.metadata.get("parent_id")
        if parent_id is None:
            results.append(chunk)
        elif parent_id not in seen:
            seen.add(parent_id)
            results.append(Document(**parent_store[parent_id]))
        if len(results) == k:
            break
    return results


if __name__ == "__main__":
    documents = fetch_documents()
    create_vector_store(documents)
    print("Ingestion complete")
