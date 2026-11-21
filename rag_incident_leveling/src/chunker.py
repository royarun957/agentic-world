from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
    SentenceTransformersTokenTextSplitter,
)


def create_chunks_using_recursive_character_text_splitter(documents, config: dict):
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=config["default_chunk_size"], chunk_overlap=config["default_chunk_overlap"]
    )
    return text_splitter.split_documents(documents)


def create_chunks_using_markdown_header_text_splitter(documents):
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "Heading 1"), ("##", "Heading 2")],
        strip_headers=False,  # keep the heading text in the chunk for better retrieval
    )
    # split_text() takes a string, so split each document and carry its metadata over.
    sections = []
    for doc in documents:
        for section in header_splitter.split_text(doc.page_content):
            section.metadata = {**doc.metadata, **section.metadata}
            sections.append(section)
    return sections


def create_chunks_using_sentence_transformers_embeddings(documents, config: dict):
    # This splitter needs a local sentence-transformers model (for its tokenizer), so it
    # always uses the huggingface entry, regardless of embedding_family.
    hf_name = next(m["name"] for m in config["text_embedding_model"] if m["family"] == "huggingface")
    text_splitter = SentenceTransformersTokenTextSplitter(model_name=hf_name)
    return text_splitter.split_documents(documents)


def create_parent_child_chunks(documents, config: dict):
    """Parents = markdown header sections (returned to the LLM).
    Children = small chunks of each parent (embedded and searched)."""
    parents = create_chunks_using_markdown_header_text_splitter(documents)
    child_splitter = RecursiveCharacterTextSplitter(
        chunk_size=config["child_chunk_size"], chunk_overlap=config["child_chunk_overlap"]
    )
    parent_store, children = {}, []
    for i, parent in enumerate(parents):
        parent_id = f"{parent.metadata['doc_type']}::{i}"
        parent_store[parent_id] = {"page_content": parent.page_content, "metadata": parent.metadata}
        for child in child_splitter.split_documents([parent]):
            child.metadata["parent_id"] = parent_id
            children.append(child)
    return parent_store, children


# Each strategy takes (documents, config) and returns (parent_store, chunks).
# parent_store is a {parent_id: {"page_content", "metadata"}} dict for strategies that
# return parents at query time, or None for flat strategies (chunks are returned as-is).
STRATEGIES = {
    "parent_child": create_parent_child_chunks,
    "recursive": lambda docs, config: (
        None,
        create_chunks_using_recursive_character_text_splitter(docs, config),
    ),
    "markdown_header": lambda docs, config: (
        None,
        create_chunks_using_markdown_header_text_splitter(docs),
    ),
    "sentence_transformers": lambda docs, config: (
        None,
        create_chunks_using_sentence_transformers_embeddings(docs, config),
    ),
}


def chunk_documents(documents, config: dict):
    """Chunk documents with the strategy named by `chunking_strategy` in config.yaml."""
    name = config["chunking_strategy"]
    if name not in STRATEGIES:
        raise ValueError(f"Unknown chunking_strategy '{name}'. Choose from: {list(STRATEGIES)}")
    return STRATEGIES[name](documents, config)
