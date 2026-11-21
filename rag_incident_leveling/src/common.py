"""Shared paths, config and embeddings, so ingestion and answering always use the same setup."""

from pathlib import Path

import yaml
from dotenv import load_dotenv
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_openai import OpenAIEmbeddings

DB_NAME = str(Path(__file__).parent.parent / "vector_db")
KNOWLEDGE_BASE = str(Path(__file__).parent.parent / "knowledgebase")
PARENT_STORE = str(Path(__file__).parent.parent / "parent_store.json")
CHILD_COLLECTION = "child_chunks"

load_dotenv(override=True)

with open(Path(__file__).parent / "config.yaml") as f:
    config = yaml.safe_load(f)


def get_openai_embeddings(config: dict):
    """Build OpenAI embeddings (text-embedding-3-small) using the name from config.yaml."""
    name = next(m["name"] for m in config["text_embedding_model"] if m["family"] == "openai")
    return OpenAIEmbeddings(model=name)


def get_embeddings(config: dict):
    """Build the embeddings object for the family set in config.yaml."""
    family = config["embedding_family"]
    models = {m["family"]: m["name"] for m in config["text_embedding_model"]}
    if family not in models:
        raise ValueError(f"Unknown embedding_family '{family}'. Choose from: {list(models)}")
    name = models[family]
    if family == "huggingface":
        return HuggingFaceEmbeddings(model_name=name)
    if family == "openai":
        return get_openai_embeddings(config)
    raise ValueError(f"Unsupported embedding family: {family}")


embeddings = get_embeddings(config)
