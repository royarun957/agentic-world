import os

from dotenv import load_dotenv
from langsmith import traceable
from openai import APIStatusError

import model_client
from context import TWIN_SYSTEM_PROMPT, linkedin, summary
from judge import FALLBACK_REPLY, review_reply
from observability import twin_tracing
from tools import tools, handle_tool_calls
from ui import CSS, THEME, build_ui

load_dotenv(override=True)

MODEL_NAME = "gemini-3.5-flash-lite"
JUDGE_MODEL = os.getenv("TWIN_JUDGE_MODEL") or MODEL_NAME
BUSY_REPLY = "Twin is temporarily busy and couldn’t finish replying. Please try again in a moment."


@traceable(name="Draft reply", run_type="llm")
def _draft(model, messages, tools):
    return model_client.get_client().chat.completions.create(model=model, messages=messages, tools=tools)


@traceable(name="Notification tools", run_type="tool")
def _notify(tool_calls):
    results = handle_tool_calls(tool_calls)
    outcomes = [
        {"tool": call.function.name, "succeeded": result["content"] == '"OK"'}
        for call, result in zip(tool_calls, results, strict=True)
    ]
    return {"results": results, "outcomes": outcomes}


def _reply_for_turn(message, history):
    messages = [{"role": "system", "content": TWIN_SYSTEM_PROMPT}, *history, {"role": "user", "content": message}]
    tool_outcomes = []
    response = _draft(MODEL_NAME, messages, tools)
    while response.choices[0].finish_reason == "tool_calls":
        tool_message = response.choices[0].message
        notification = _notify(tool_message.tool_calls)
        tool_outcomes.extend(notification["outcomes"])
        messages = [*messages, tool_message, *notification["results"]]
        response = _draft(MODEL_NAME, messages, tools)
    return review_reply(
        JUDGE_MODEL,
        response.choices[0].message.content,
        profile=linkedin,
        summary=summary,
        tool_outcomes=tool_outcomes,
    )


@traceable(name="Twin chat")
def _chat(message, history):
    try:
        reply = _reply_for_turn(message, history)
    except APIStatusError as exc:
        if exc.status_code != 503:
            raise
        return {"reply": BUSY_REPLY, "fallback": True, "reason": "model_overloaded"}
    return {"reply": reply, "fallback": reply == FALLBACK_REPLY}


def chat(message, history):
    with twin_tracing():
        return _chat(message, history)["reply"]


def launch():
    # Render injects PORT and requires the service to listen on all interfaces.
    server = {}
    if port := os.getenv("PORT"):
        server = {"server_name": "0.0.0.0", "server_port": int(port)}
    build_ui(chat).launch(css=CSS, theme=THEME, footer_links=["settings"], **server)


if __name__ == "__main__":
    launch()
