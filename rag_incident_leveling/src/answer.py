from openai import OpenAI
from pydantic import BaseModel, Field

try:  # run as `python src/answer.py` or imported as part of a package
    from common import config
    from ingester import retrieve
except ImportError:
    from .common import config
    from .ingester import retrieve

openai = OpenAI()

RETRIEVAL_K = config["retrieval_k"]

class Result(BaseModel):
    page_content: str
    metadata: dict

class RankOrder(BaseModel):
    order: list[int] = Field(
        description="The order of relevance of chunks, from most relevant to least relevant, by chunk id number"
    )


SYSTEM_PROMPT = """
You are a knowledgeable, friendly assistant representing the company Insurellm.
You are chatting with a user about Insurellm.
Your answer will be evaluated for accuracy, relevance and completeness, so make sure it only answers the question and fully answers it.
If you don't know the answer, say so.
For context, here are specific extracts from the Knowledge Base that might be directly relevant to the user's question:
{context}

With this context, please answer the user's question. Be accurate, relevant and complete.
"""

def rewrite_query(question, history=None):
    """Rewrite the user's question to be a more specific question that is more likely to surface relevant content in the Knowledge Base."""
    if history is None:
        history = []

    message = f"""
You are in a conversation with a user.
You are about to look up information in a Knowledge Base to answer the user's question.

This is the history of your conversation so far with the user:
{history}

And this is the user's current question:
{question}

Since the conversation is contextual, understand the meaning of the user question and add details based on the history.
Condense everything in a single contextually-rich VERY short and specific question, most likely to surface content.

EXAMPLE:
user: what   is the Incident Leveling Process? -> Query: what is the Incident Leveling Process?
assistant: The Incident Leveling Process is a process that helps to level incidents.
user: what is the Incident Leveling Process? -> Query: what is the Incident Leveling Process?
...

IMPORTANT: Respond ONLY with the precise knowledgebase query, nothing else. Do not include any other text or commentary.
"""
    response = openai.chat.completions.create(model=config["model"], messages=[{"role": "system", "content": message}])
    return response.choices[0].message.content


def fetch_context_unranked(question):
    # Strategy-agnostic: returns parent sections or flat chunks depending on chunking_strategy.
    docs = retrieve(question, k=RETRIEVAL_K)
    return [Result(page_content=d.page_content, metadata=d.metadata) for d in docs]

def merge_chunks(chunks, reranked):
    merged = chunks[:]
    existing = [chunk.page_content for chunk in chunks]
    for chunk in reranked:
        if chunk.page_content not in existing:
            merged.append(chunk)
    return merged

def rerank(question, chunks):
    system_prompt = """
You are a document re-ranker.
You are provided with a question and a list of relevant chunks of text from a query of a knowledge base.
The chunks are provided in the order they were retrieved; this should be approximately ordered by relevance, but you may be able to improve on that.
You must rank order the provided chunks by relevance to the question, with the most relevant chunk first.
Reply only with the list of ranked chunk ids, nothing else. Include all the chunk ids you are provided with, reranked.
"""
    user_prompt = f"The user has asked the following question:\n\n{question}\n\nOrder all the chunks of text by relevance to the question, from most relevant to least relevant. Include all the chunk ids you are provided with, reranked.\n\n"
    user_prompt += "Here are the chunks:\n\n"
    for index, chunk in enumerate(chunks):
        user_prompt += f"# CHUNK ID: {index + 1}:\n\n{chunk.page_content}\n\n"
    user_prompt += "Reply only with the list of ranked chunk ids, nothing else."
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    response = openai.chat.completions.parse(model=config["model"], messages=messages, response_format=RankOrder)
    order = response.choices[0].message.parsed.order
    # The model can return out-of-range or duplicate ids, or skip some: keep valid unique ids
    # in its order, then append anything it left out in the original retrieval order.
    valid = list(dict.fromkeys(i for i in order if 1 <= i <= len(chunks)))
    valid += [i for i in range(1, len(chunks) + 1) if i not in valid]
    return [chunks[i - 1] for i in valid]

def fetch_context(original_question, history=None):
    rewritten_question = rewrite_query(original_question, history)
    print(rewritten_question)
    chunks1 = fetch_context_unranked(original_question)
    chunks2 = fetch_context_unranked(rewritten_question)
    chunks = merge_chunks(chunks1, chunks2)
    reranked = rerank(original_question, chunks)
    return reranked

def make_rag_messages(question, history, chunks):
    context = "\n\n".join(
        f"Extract from {chunk.metadata['source']}:\n{chunk.page_content}" for chunk in chunks
    )
    system_prompt = SYSTEM_PROMPT.format(context=context)
    return (
        [{"role": "system", "content": system_prompt}]
        + history
        + [{"role": "user", "content": question}]
    )


def answer_question(question: str, history: list[dict] = []) -> tuple[str, list]:
    """
    Answer a question using RAG and return the answer and the retrieved context
    """
    chunks = fetch_context(question, history)
    messages = make_rag_messages(question, history, chunks)
    response = openai.chat.completions.create(model=config["model"], messages=messages)
    return response.choices[0].message.content, chunks

if __name__ == "__main__":
    answer, _ = answer_question("what is the Incident Leveling Process?",[])
    print(answer)