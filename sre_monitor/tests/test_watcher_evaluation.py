import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.graph import END
from langgraph.types import Command
from langsmith import tracing_context

from sre_monitor.backend import agents, engine, tracing, watcher_evaluation as evaluation
from sre_monitor.backend.settings import LLMAsJudgeConfig, Settings, TracingConfig


def candidate(key: str) -> dict:
    return {
        "key": key,
        "title": "Webhook delivery failures",
        "status": "identified",
        "components": ["Webhooks"],
        "updates": ["Webhook deliveries are failing only in Tokyo."],
    }


class TraceHandler(BaseCallbackHandler):
    last_trace_id = None

    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, **kwargs):
        if parent_run_id is None:
            self.last_trace_id = f"trace-{inputs['candidates'][0]['key']}"


class JudgeConfigTests(unittest.TestCase):
    def test_new_and_legacy_config_keys(self):
        config = {"enabled": True, "timeout_seconds": 5, "llm": {"provider": "openai", "openai_model": "judge"}}
        for key in ("llm_as_judge", "watcher_evaluation"):
            with self.subTest(key=key):
                settings = Settings.model_validate({"services": [], key: config})
                self.assertEqual(settings.llm_as_judge, LLMAsJudgeConfig.model_validate(config))
                self.assertIn("llm_as_judge", settings.model_dump())

    def test_new_key_takes_precedence_and_judge_defaults_to_disabled(self):
        settings = Settings.model_validate({
            "services": [], "llm_as_judge": {"enabled": False}, "watcher_evaluation": {"enabled": True},
        })
        self.assertFalse(settings.llm_as_judge.enabled)
        self.assertFalse(Settings(services=[]).llm_as_judge.enabled)


class WatcherEvaluationTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_watcher_node_grades_only_matched_reports_on_their_own_trace(self):
        release_judge = asyncio.Event()
        alerts = []
        langfuse = Mock()
        settings = SimpleNamespace(
            tracing=TracingConfig(enabled=False), llm_as_judge=LLMAsJudgeConfig(enabled=True)
        )

        async def watch(messages):
            entries = json.loads(messages[-1].content)
            actual = [
                agents.IncidentReport(
                    key=entry["key"],
                    is_service_incident=True,
                    summary=f"Webhook delivery is failing {'worldwide' if entry['key'] == 'bad' else 'only in Tokyo'}.",
                    affected=["Webhooks"],
                )
                for entry in reversed(entries)
                if entry["key"] != "missing"
            ]
            return agents.WatchReport(reports=[
                agents.IncidentReport(key="unmatched", is_service_incident=True, summary="No entry.", affected=[]),
                *actual,
            ])

        async def route(state):
            return Command(goto="notifier" if "reports" in state else "status_watcher")

        async def notify(state):
            alerts.append(state["candidates"][0]["key"])
            return Command(goto=END, update={"emails": [{"sent": True}]})

        async def judge(payload):
            await release_judge.wait()
            data = json.loads(payload)
            self.assertIn("only in Tokyo", data["vendor_entry"]["updates"][0])
            self.assertEqual(set(data["watcher_report"]), {"summary", "affected"})
            inaccurate = "worldwide" in data["watcher_report"]["summary"]
            return evaluation.FaithfulnessGrade(score=int(not inaccurate), reason="Vendor said Tokyo only.")

        model = Mock()
        model.with_structured_output.return_value.ainvoke = AsyncMock(side_effect=watch)
        with (
            patch.object(agents, "orchestrator", route),
            patch.object(agents, "notifier", notify),
            patch.object(agents, "get_llm", return_value=model),
            patch.object(agents, "store"),
            patch.object(tracing, "deepeval_callback", BaseCallbackHandler()),
            patch.object(tracing, "_langfuse_handler", side_effect=TraceHandler),
            patch.object(evaluation, "CallbackHandler", TraceHandler),
            patch.object(evaluation, "get_settings", return_value=settings),
            patch.object(evaluation, "get_client", return_value=langfuse),
            patch.object(evaluation, "judge_report", side_effect=judge) as judge_call,
            tracing_context(enabled=False),
        ):
            with patch.object(agents, "team", agents.build_graph()):
                good, bad = await asyncio.wait_for(asyncio.gather(
                    agents.run_incident_alert([candidate("good"), candidate("also-good"), candidate("missing")]),
                    agents.run_incident_alert([candidate("bad")]),
                ), timeout=3)
            self.assertCountEqual(alerts, ["good", "bad"])
            self.assertEqual(good["emails"], bad["emails"])
            self.assertEqual(good["reports"][-1]["summary"], candidate("missing")["updates"][0])
            langfuse.create_score.assert_not_called()
            release_judge.set()
            await evaluation.drain_watcher_evaluations()

        self.assertEqual(judge_call.await_count, 3)
        self.assertEqual({
            call.kwargs["metadata"]["incident_key"]: (call.kwargs["trace_id"], call.kwargs["value"])
            for call in langfuse.create_score.call_args_list
        }, {"good": ("trace-good", 1), "also-good": ("trace-good", 1), "bad": ("trace-bad", 0)})

    async def test_langsmith_feedback_uses_original_run_project_and_incident(self):
        run = SimpleNamespace(id=uuid4(), trace_id=uuid4(), session_name="SRE Test", session_id=None)
        project_id = uuid4()
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.read_project.return_value.id = project_id
        settings = SimpleNamespace(
            tracing=TracingConfig(enabled=True), llm_as_judge=LLMAsJudgeConfig(enabled=True)
        )
        grade = evaluation.FaithfulnessGrade(score=0, reason="Tokyo only, not worldwide.")
        with (
            patch.object(evaluation, "get_settings", return_value=settings),
            patch.object(evaluation, "tracing_is_enabled", return_value=True),
            patch.object(evaluation, "get_current_run_tree", return_value=run),
            patch.object(evaluation, "AsyncClient", return_value=client),
            patch.object(evaluation, "judge_report", return_value=grade),
        ):
            live = evaluation.WatcherEvaluation.for_run([])
            live.schedule([candidate("bad")], {"bad": {"summary": "Worldwide", "affected": []}})
            await evaluation.drain_watcher_evaluations()

        client.read_project.assert_awaited_once_with(project_name="SRE Test")
        client.create_feedback.assert_awaited_once_with(
            run_id=run.id, trace_id=run.trace_id, session_id=project_id, key="watcher_faithfulness",
            score=0, comment="bad: Tokyo only, not worldwide.",
            extra={"incident_key": "bad"}, feedback_source_type="model",
        )

    async def test_one_off_finishes_alerts_then_waits_for_judge_with_a_deadline(self):
        events = []
        config = LLMAsJudgeConfig(enabled=True, timeout_seconds=0.05)
        live = evaluation.WatcherEvaluation(config, None, SimpleNamespace(last_trace_id="trace"))

        async def hung_judge(payload):
            events.append("judge started")
            try:
                await asyncio.Future()
            finally:
                events.append("judge stopped")

        async def poll():
            live.schedule([candidate("slow")], {"slow": {"summary": "Tokyo only.", "affected": []}})
            events.append("alert sent")

        with (
            patch.object(evaluation, "judge_report", side_effect=hung_judge),
            patch.object(evaluation, "get_client") as langfuse,
            self.assertLogs(evaluation.logger, level="WARNING") as logs,
        ):
            await asyncio.wait_for(engine._run_one_off(poll()), timeout=1)
            self.assertEqual(events, ["alert sent", "judge started", "judge stopped"])
            langfuse.assert_not_called()
        self.assertIn("Watcher evaluation timed out", logs.output[0])

    async def test_disabled_or_no_trace_does_not_make_judge_calls(self):
        for enabled in (False, True):
            settings = SimpleNamespace(
                tracing=TracingConfig(enabled=False),
                llm_as_judge=LLMAsJudgeConfig(enabled=enabled),
            )
            with patch.object(evaluation, "get_settings", return_value=settings):
                self.assertIsNone(evaluation.WatcherEvaluation.for_run([]))


if __name__ == "__main__":
    unittest.main()
