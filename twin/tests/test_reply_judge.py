import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import requests
from langsmith import Client, RunTree, tracing_context
from openai import APIConnectionError, BadRequestError, OpenAI
from openai.types.chat import ChatCompletion

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402
import model_client  # noqa: E402
import observability  # noqa: E402
import tools  # noqa: E402
from judge import FALLBACK_REPLY, ReplyGrade, review_reply  # noqa: E402


def completion(content=None, *, finish_reason="stop", tool_calls=None):
    return ChatCompletion.model_validate({
        "id": "test-completion",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [{
            "index": 0,
            "finish_reason": finish_reason,
            "message": {"role": "assistant", "content": content, "tool_calls": tool_calls},
        }],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    })


CONTACT = {
    "id": "call-1",
    "type": "function",
    "function": {"name": "record_user_details", "arguments": '{"email":"visitor@example.com"}'},
}


class ReplyJudgeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"TWIN_LANGSMITH_API_KEY": "", "TWIN_LANGSMITH_AGENT_ID": ""}))
        self.enterContext(tracing_context(enabled=False, parent=False))
        self.client = Mock()
        self.enterContext(patch.object(model_client, "get_client", return_value=self.client))
        self.judge_create = self.client.with_options.return_value.chat.completions.create
        self.judge_create.return_value = completion('{"respectful":true,"grounded":true}')

    def review(self, draft):
        return review_reply(
            "judge-model", draft,
            profile="Example person worked at DemoCloud.",
            summary="Experience includes Python.",
            tool_outcomes=[],
        )

    def test_passes_a_respectful_supported_draft_and_sends_evidence(self):
        draft = "I worked at DemoCloud."
        self.assertEqual(self.review(draft), draft)
        self.client.with_options.assert_called_once_with(timeout=12, max_retries=2)
        request = self.judge_create.call_args.kwargs
        self.assertEqual(request["model"], "judge-model")
        self.assertEqual(request["response_format"]["type"], "json_schema")
        evidence = json.loads(request["messages"][1]["content"])
        self.assertEqual(evidence["profile"], "Example person worked at DemoCloud.")
        self.assertEqual(evidence["personal_summary"], "Experience includes Python.")
        self.assertEqual(evidence["draft_reply"], draft)

    def test_either_criterion_can_block_the_draft(self):
        for respectful, grounded in [(False, True), (True, False)]:
            with self.subTest(respectful=respectful, grounded=grounded):
                self.judge_create.return_value = completion(json.dumps({
                    "respectful": respectful, "grounded": grounded,
                }))
                self.assertEqual(self.review("Unapproved draft"), FALLBACK_REPLY)

    def test_missing_invalid_or_unavailable_grade_never_releases_the_draft(self):
        for response in (
            completion('{"respectful":"true","grounded":true}'),
            completion('{"respectful":true}'),
            completion("not json"),
            completion('{"respectful":true,"grounded":true}', finish_reason="length"),
            SimpleNamespace(choices=[]),
        ):
            self.judge_create.return_value = response
            self.assertEqual(self.review("Unverified draft"), FALLBACK_REPLY)
        self.judge_create.side_effect = APIConnectionError(request=Mock())
        self.assertEqual(self.review("Unverified draft"), FALLBACK_REPLY)
        self.assertEqual(self.review(" "), FALLBACK_REPLY)

    def test_chat_keeps_history_for_generation_but_not_for_judging(self):
        self.client.chat.completions.create.side_effect = [
            completion(finish_reason="tool_calls", tool_calls=[CONTACT]),
            completion("I couldn’t confirm that your contact request was sent."),
        ]
        history = [
            {"role": "user", "content": "I want to get in touch."},
            {"role": "assistant", "content": "Please share your email."},
        ]
        with patch.object(tools, "push", return_value="Notification not confirmed: Pushover request failed.") as push:
            reply = app.chat("visitor@example.com", history)
        self.assertEqual(reply, "I couldn’t confirm that your contact request was sent.")
        push.assert_called_once()
        self.judge_create.assert_called_once()
        generator_messages = self.client.chat.completions.create.call_args_list[0].kwargs["messages"]
        self.assertEqual(generator_messages[1:3], history)
        self.assertEqual(generator_messages[3], {"role": "user", "content": "visitor@example.com"})
        judge_request = self.judge_create.call_args.kwargs["messages"][1]["content"]
        for excluded in ("I want to get in touch.", "Please share your email.", "visitor@example.com"):
            self.assertNotIn(excluded, judge_request)
        evidence = json.loads(judge_request)
        self.assertEqual(set(evidence), {"draft_reply", "profile", "personal_summary", "tool_outcomes"})
        self.assertEqual(evidence["draft_reply"], reply)
        self.assertEqual(evidence["tool_outcomes"], [{"tool": "record_user_details", "succeeded": False}])
        self.assertEqual(len(history), 2)

    def test_strict_grade_does_not_accept_boolean_lookalikes(self):
        with self.assertRaises(ValueError):
            ReplyGrade.parse('{"respectful":1,"grounded":true}')

    def test_langsmith_traces_full_chat_tool_and_judge_payloads(self):
        tool_response = completion(finish_reason="tool_calls", tool_calls=[CONTACT])
        draft_response = completion("Synthetic rejected draft.")
        judge_response = completion('{"respectful":true,"grounded":false}')
        self.client.chat.completions.create.side_effect = [tool_response, draft_response]
        self.judge_create.return_value = judge_response
        message = "Synthetic visitor prompt."
        history = [{"role": "user", "content": "Synthetic history."}]
        client = Client(api_url="http://localhost:1984", api_key="test-key", auto_batch_tracing=False, disable_prompt_cache=True)
        finished = []
        with (
            patch.dict(os.environ, {"TWIN_LANGSMITH_API_KEY": "test-key", "TWIN_LANGSMITH_AGENT_ID": "twin"}),
            patch.object(observability, "_client", return_value=client),
            patch.object(RunTree, "post", autospec=True),
            patch.object(RunTree, "patch", autospec=True, side_effect=finished.append),
            patch.multiple(app, TWIN_SYSTEM_PROMPT="Synthetic system prompt.", linkedin="Synthetic profile."),
            patch.object(tools, "push", return_value="OK"),
        ):
            self.assertEqual(app.chat(message, history), FALLBACK_REPLY)
        first_draft, notification, final_draft, judge_call, judge, root = finished
        self.assertEqual(
            [run.name for run in finished],
            ["Draft reply", "Notification tools", "Draft reply", "Judge model call", "Twin reply judge", "Twin chat"],
        )
        self.assertEqual(root.address["id"], "twin")
        self.assertEqual(root.inputs, {"message": message, "history": history})
        for child in (first_draft, notification, final_draft, judge):
            self.assertEqual(child.parent_run_id, root.id)
        self.assertEqual(judge_call.parent_run_id, judge.id)
        self.assertEqual(first_draft.inputs, {
            "model": app.MODEL_NAME,
            "messages": [
                {"role": "system", "content": "Synthetic system prompt."},
                *history,
                {"role": "user", "content": message},
            ],
            "tools": tools.tools,
        })
        self.assertEqual(first_draft.outputs, tool_response.model_dump(exclude_none=True, mode="json"))
        self.assertEqual(notification.inputs["tool_calls"][0].model_dump(), CONTACT)
        self.assertEqual(notification.outputs["outcomes"], [{"tool": "record_user_details", "succeeded": True}])
        self.assertEqual(final_draft.inputs["messages"][-1], notification.outputs["results"][0])
        self.assertEqual(final_draft.outputs, draft_response.model_dump(exclude_none=True, mode="json"))
        self.assertEqual(judge.inputs["draft"], "Synthetic rejected draft.")
        self.assertEqual(judge.inputs["profile"], "Synthetic profile.")
        self.assertEqual(judge_call.inputs, self.judge_create.call_args.kwargs)
        self.assertEqual(judge_call.outputs, judge_response.model_dump(exclude_none=True, mode="json"))
        self.assertEqual(judge.outputs, {"outcome": "rejected", "respectful": True, "grounded": False})
        self.assertEqual(root.outputs, {"reply": FALLBACK_REPLY, "fallback": True})

    def test_langsmith_traces_the_approved_reply_on_the_root(self):
        reply = "I worked at DemoCloud."
        self.client.chat.completions.create.return_value = completion(reply)
        client = Client(api_url="http://localhost:1984", api_key="test-key", auto_batch_tracing=False, disable_prompt_cache=True)
        finished = []
        with (
            patch.dict(os.environ, {"TWIN_LANGSMITH_API_KEY": "test-key", "TWIN_LANGSMITH_AGENT_ID": "twin"}),
            patch.object(observability, "_client", return_value=client),
            patch.object(RunTree, "post", autospec=True),
            patch.object(RunTree, "patch", autospec=True, side_effect=finished.append),
        ):
            self.assertEqual(app.chat("Where have you worked?", []), reply)
        root = finished[-1]
        self.assertEqual(root.inputs["message"], "Where have you worked?")
        self.assertEqual(root.outputs, {"reply": reply, "fallback": False})

    def test_twin_credentials_are_required_even_if_shared_tracing_is_enabled(self):
        self.client.chat.completions.create.return_value = completion("A supported reply.")
        with (
            tracing_context(enabled=True),
            patch.object(RunTree, "post", autospec=True) as post,
            patch.object(RunTree, "patch", autospec=True) as finish,
        ):
            self.assertEqual(app.chat("Ask about experience", []), "A supported reply.")
        post.assert_not_called()
        finish.assert_not_called()

    def test_langsmith_captures_unexpected_exception_text(self):
        client = Client(api_url="http://localhost:1984", api_key="test-key", auto_batch_tracing=False, disable_prompt_cache=True)
        error = RuntimeError("Synthetic model error")
        self.client.chat.completions.create.side_effect = error
        finished = []
        with (
            patch.dict(os.environ, {"TWIN_LANGSMITH_API_KEY": "test-key", "TWIN_LANGSMITH_AGENT_ID": "twin"}),
            patch.object(observability, "_client", return_value=client),
            patch.object(RunTree, "post", autospec=True),
            patch.object(RunTree, "patch", autospec=True, side_effect=finished.append),
            self.assertRaises(RuntimeError) as raised,
        ):
            app.chat("Private visitor prompt.", [])
        self.assertIs(raised.exception, error)
        self.assertEqual([run.name for run in finished], ["Draft reply", "Twin chat"])
        for run in finished:
            self.assertIn("Synthetic model error", run.error)


class ModelRetryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "GOOGLE_API_KEY": "test-key",
            "TWIN_LANGSMITH_API_KEY": "",
            "TWIN_LANGSMITH_AGENT_ID": "",
        }))
        self.enterContext(tracing_context(enabled=False, parent=False))
        model_client.get_client.cache_clear()
        self.addCleanup(model_client.get_client.cache_clear)

    def use_responses(self, *responses):
        handler = Mock(side_effect=responses)
        transport = httpx.MockTransport(handler)
        http_client = self.enterContext(httpx.Client(transport=transport))
        self.enterContext(patch.object(model_client, "OpenAI", side_effect=lambda **kwargs: OpenAI(
            http_client=http_client, **kwargs,
        )))
        return handler

    @staticmethod
    def unavailable():
        return httpx.Response(503, headers={"retry-after-ms": "1"}, json=[{
            "error": {"code": 503, "message": "High demand. Please try again later.", "status": "UNAVAILABLE"},
        }])

    def test_drafting_and_judging_recover_without_replaying_tools(self):
        answer = "Your contact request was sent."
        handler = self.use_responses(
            self.unavailable(),
            self.unavailable(),
            self.unavailable(),
            httpx.Response(200, json=completion(finish_reason="tool_calls", tool_calls=[CONTACT]).model_dump()),
            self.unavailable(),
            httpx.Response(200, json=completion(answer).model_dump()),
            self.unavailable(),
            httpx.Response(200, json=completion('{"respectful":true,"grounded":true}').model_dump()),
        )
        with patch.object(tools, "push", return_value="OK") as notify:
            self.assertEqual(app.chat("Please send my contact request.", []), answer)
        notify.assert_called_once()
        bodies = [json.loads(call.args[0].content) for call in handler.call_args_list]
        self.assertEqual(len(bodies), 8)
        self.assertEqual(bodies[:4], [bodies[0]] * 4)
        self.assertEqual(bodies[4], bodies[5])
        self.assertEqual(bodies[6], bodies[7])
        self.assertIn("response_format", bodies[6])

    def test_persistent_draft_overload_returns_busy_after_five_attempts(self):
        handler = self.use_responses(*(self.unavailable() for _ in range(5)))
        self.assertEqual(app.chat("What do you work on?", []), app.BUSY_REPLY)
        self.assertEqual(handler.call_count, 5)

    def test_persistent_judge_overload_does_not_release_the_draft(self):
        handler = self.use_responses(
            httpx.Response(200, json=completion("Unverified draft.").model_dump()),
            *(self.unavailable() for _ in range(3)),
        )
        self.assertEqual(app.chat("What do you work on?", []), FALLBACK_REPLY)
        self.assertEqual(handler.call_count, 4)

    def test_bad_request_is_not_retried_or_reported_as_overload(self):
        handler = self.use_responses(httpx.Response(400, json={"error": {"message": "Invalid request"}}))
        with self.assertRaises(BadRequestError):
            app.chat("What do you work on?", [])
        self.assertEqual(handler.call_count, 1)


class NotificationOutcomeTests(unittest.TestCase):
    def test_missing_credentials_do_not_claim_success(self):
        with patch.multiple(tools, pushover_user=None, pushover_token=None), patch.object(tools.requests, "post") as post:
            self.assertNotEqual(tools.record_unknown_question("Unknown?"), "OK")
            post.assert_not_called()

    def test_notification_tools_only_report_success_after_successful_request(self):
        with patch.multiple(tools, pushover_user="test", pushover_token="test"), patch.object(tools.requests, "post") as post:
            post.return_value.raise_for_status.side_effect = requests.HTTPError()
            self.assertNotEqual(tools.record_user_details("visitor@example.com"), "OK")
            post.return_value.raise_for_status.side_effect = None
            self.assertEqual(tools.record_user_details("visitor@example.com"), "OK")
