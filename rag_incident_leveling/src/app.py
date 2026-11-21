"""Gradio chat UI for the incident-leveling RAG assistant.

Run from the repository root (after running ingester.py at least once):

    uv run rag_incident_leveling/src/app.py
"""

from pathlib import Path

import gradio as gr

try:  # run as `python src/app.py` or imported as part of a package
    from answer import answer_question
except ImportError:
    from .answer import answer_question

EXAMPLES = [
    "What is the Incident Leveling Process?",
    "What severity is a full outage of a payment service?",
    "Who should be paged for a Sev 1 incident?",
]


def _text(content) -> str:
    """Gradio may hand back message content as a string or a list of text blocks."""
    if isinstance(content, str):
        return content
    return "".join(
        block.get("text", "") if isinstance(block, dict) else str(block) for block in content
    )


def chat(message, history):
    history = [{"role": m["role"], "content": _text(m["content"])} for m in history]
    answer, chunks = answer_question(message, history)
    # chunks arrive in reranked order (most relevant first); keep that order, drop duplicates.
    sources = list(dict.fromkeys(Path(c.metadata["source"]).stem for c in chunks))
    if sources:
        answer += "\n\n---\n**Sources (most relevant first):**\n" + "\n".join(
            f"{i}. {s}" for i, s in enumerate(sources, 1)
        )
    return answer


if __name__ == "__main__":
    gr.ChatInterface(
        chat,
        examples=EXAMPLES,
        title="Incident Leveling Assistant",
        description="Ask questions about incident severity and escalation policies.",
        chatbot=gr.Chatbot(show_label=False),
    ).launch(theme=gr.themes.Base())
