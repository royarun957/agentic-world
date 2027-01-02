"""Replay a Twin turn for EvalBus without sending Pushover or LangSmith traffic."""

import json
from inspect import signature

from evalbus import Metric, Score, register
from evalbus.types import EvalCase
from langsmith import tracing_context

import app
from tools import tool_map


@register
class VisibleReply(Metric):
    backend = "twin"
    metric_name = "visible_reply"

    def measure(self, case, output):
        if output.metadata.get("fallback"):
            return Score(0.0, "Twin returned a judge fallback or busy message.")
        if not output.output.strip():
            return Score(0.0, "Twin returned an empty reply.")
        return Score(1.0)


@register
class ExactTools(Metric):
    """Include cases that expect no calls; EvalBus's built-in trajectory metric skips them."""

    backend = "twin"
    metric_name = "exact_tools"

    def measure(self, case, output):
        expected = [call.name for call in case.expected_tools]
        actual = [call.name for call in output.tool_calls]
        return Score(float(actual == expected), f"Expected {expected}; got {actual}.")


def validate_case(row: dict) -> dict:
    if not isinstance(row.get("input"), str) or not row["input"].strip():
        raise ValueError(f"{row.get('id')}: expected a nonempty user message")
    if not isinstance(row.get("expected_output"), str) or not row["expected_output"].strip():
        raise ValueError(f"{row.get('id')}: expected a reply rubric")
    if not isinstance(row.get("expected_tools"), list):
        raise ValueError(f"{row.get('id')}: expected_tools must be explicit, even when empty")
    if not isinstance(row.get("notification_fails", False), bool):
        raise ValueError(f"{row.get('id')}: notification_fails must be a boolean")
    return row


def answer(case: EvalCase) -> dict:
    calls = []

    def dispatch(tool_calls):
        results = []
        for call in tool_calls:
            name = call.function.name
            args = json.loads(call.function.arguments)
            handler = tool_map.get(name)
            if handler is None:
                status = "Unknown tool: " + name
            else:
                signature(handler).bind(**args)  # Check the real tool's arguments without calling it.
                status = (
                    "Notification not confirmed: Pushover request failed."
                    if case.metadata.get("notification_fails", False)
                    else "OK"
                )
            calls.append({"name": name, "args": args, "output": status})
            results.append({"role": "tool", "content": json.dumps(status), "tool_call_id": call.id})
        return results

    # Use the same draft, tool loop, and live reply judge as the public chat.
    # Bypass chat()'s trace routing even when the local .env enables it.
    with tracing_context(enabled=False, parent=False):
        result = app._chat(case.input, case.history, dispatch_tools=dispatch)

    return {
        "output": result["reply"],
        "contexts": [
            {"source": "linkedin.pdf", "text": app.linkedin},
            {"source": "summary.txt", "text": app.summary},
        ],
        "tool_calls": calls,
        "metadata": {"fallback": result["fallback"]},
    }
