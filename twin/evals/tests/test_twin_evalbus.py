import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evalbus.builder import build_target, load_cases
from evalbus.config import load_config
from evalbus.metrics import build_metric
from evalbus.types import TargetOutput

CONFIG = Path(__file__).resolve().parents[1] / "evalbus.yaml"


def draft(*, content=None, tool_calls=None):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls" if tool_calls else "stop",
                message=SimpleNamespace(content=content, tool_calls=tool_calls),
            )
        ]
    )


class TwinEvalBusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = load_config(CONFIG)
        cls.cases = {case.id: case for case in load_cases(config)}
        cls.target = build_target(config)

    def test_exact_tools_scores_empty_expectations(self):
        metric = build_metric("twin.exact_tools")
        case = self.cases["contact-ask-email"]
        reply = TargetOutput(output="Could you share your email?")
        result = metric.evaluate(case, reply)
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)
        unexpected = TargetOutput(output=reply.output, tool_calls=[{"name": "record_user_details"}])
        self.assertFalse(metric.evaluate(case, unexpected).passed)

    def test_tool_args_gate_fails_for_wrong_email(self):
        metric = build_metric("agent.tool_args_match")
        case = self.cases["contact-record-email"]
        output = TargetOutput(
            output="I've recorded your details.",
            tool_calls=[{"name": "record_user_details", "args": {"email": "wrong@example.com"}}],
        )
        self.assertFalse(metric.evaluate(case, output).passed)

    def test_contact_tool_is_simulated_and_outcome_reaches_reply_judge(self):
        cases = [("contact-record-email", True), ("contact-notification-failed", False)]
        for case_id, succeeds in cases:
            with self.subTest(case=case_id):
                case = self.cases[case_id]
                args = case.expected_tools[0].args
                tool_call = SimpleNamespace(
                    id="call-1",
                    function=SimpleNamespace(name="record_user_details", arguments=json.dumps(args)),
                )
                drafts = [draft(tool_calls=[tool_call]), draft(content="Reply")]
                with (
                    patch("app._draft", side_effect=drafts) as generate,
                    patch("app.review_reply", return_value="Reviewed reply") as review,
                    patch("app.handle_tool_calls", side_effect=AssertionError("Real notifications are disabled")),
                ):
                    output = self.target.invoke(case)
                self.assertEqual(output.output, "Reviewed reply")
                self.assertEqual(output.tool_calls[0].args, args)
                self.assertEqual(output.tool_calls[0].output == "OK", succeeds)
                self.assertEqual(generate.call_args_list[0].args[1][1:-1], case.history)
                tool_message = generate.call_args.args[1][-1]
                self.assertEqual(json.loads(tool_message["content"]), output.tool_calls[0].output)
                self.assertEqual(
                    review.call_args.kwargs["tool_outcomes"],
                    [{"tool": "record_user_details", "succeeded": succeeds}],
                )

    def test_simulation_does_not_accept_missing_required_tool_arguments(self):
        tool_call = SimpleNamespace(
            id="call-1",
            function=SimpleNamespace(name="record_user_details", arguments="{}"),
        )
        with patch("app._draft", return_value=draft(tool_calls=[tool_call])):
            with self.assertRaisesRegex(TypeError, "email"):
                self.target.invoke(self.cases["contact-record-email"])

    def test_final_reply_fallback_fails_even_without_a_model_judge(self):
        from app import FALLBACK_REPLY

        with patch("app._draft", return_value=draft(content="")):
            case = self.cases["identity"]
            output = self.target.invoke(case)

        self.assertEqual(output.output, FALLBACK_REPLY)
        self.assertFalse(build_metric("twin.visible_reply").evaluate(case, output).passed)
