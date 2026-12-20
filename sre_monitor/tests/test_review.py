import asyncio
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, patch

from langgraph.graph import END
from langgraph.types import Command
from langsmith import tracing_context

from sre_monitor.backend import agents, review, store
from sre_monitor.backend.settings import Settings
from sre_monitor.backend.sources import Incident


def incident_item(key: str = "ExampleCloud:1", **changes) -> dict:
    return {
        "key": key, "service": "ExampleCloud", "title": "API errors", "status": "identified",
        "impact": "major", "updates": ["API errors reported in São Paulo."], "summary": "API errors in São Paulo.",
        "link": "https://example.com/status", "affected": ["São Paulo"], "kind": "new",
        "severity": "SEV2", "global_impact": True, "priority": True, "rationale": "Potential broad disruption.",
        "verification": {"global_evidence": False, "summary": "No independent reports outside São Paulo."},
        "is_service_incident": True, **changes,
    }


class HumanReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        data_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(store, DATA_DIR=data_dir, DB_PATH=data_dir / "monitor.db", _initialised=False))
        self.enterContext(patch.object(review, "get_settings", return_value=Settings(services=[])))
        self.sender = AsyncMock(return_value=[{"sent": True, "subject": "Test notification"}])

    def save_incident(self, item: dict, **overrides) -> None:
        store.upsert_incident(Incident(**{
            "service": item["service"], "incident_id": item["key"].split(":")[-1],
            "name": item["title"], "status": item["status"], "impact": item["impact"],
            "link": item["link"], "created_at": store.utcnow(), **overrides,
        }))

    def test_only_unsupported_open_global_alerts_are_held(self):
        self.assertTrue(review.needs_review(incident_item()))
        self.assertTrue(review.needs_review(incident_item(verification=None)))
        for overrides in (
            {"global_impact": False},
            {"verification": {"global_evidence": True}},
            {"impact": "critical", "severity": "SEV1"},
            {"status": "resolved"},
        ):
            self.assertFalse(review.needs_review(incident_item(**overrides)))

    def test_disabled_gate_keeps_the_existing_route(self):
        item = incident_item()
        state = {
            "mode": "incident_alert", "reports": [item], "triage": [item],
            "verification": [item["verification"]], "candidates": [item],
        }
        with patch.object(agents, "get_settings", return_value=Settings(services=[])):
            self.assertEqual(agents._required_next(state), "notifier")

    async def test_seed_flag_uses_the_fixture_and_can_be_repeated(self):
        with patch("sys.argv", ["review", "--seed-demo"]), redirect_stdout(io.StringIO()) as output:
            await asyncio.to_thread(review.main)
        first, = await review.list_reviews()
        self.assertIn(first["review_id"], output.getvalue())
        self.assertTrue(first["dry_run"])
        self.assertEqual(first["incident_key"], "DemoCloud:human-review-demo")
        self.assertEqual(first["proposed_scope"], "global")
        self.assertIn("São Paulo", first["vendor_updates"][0])

        # A regular poll can remove the demo incident, but the explicit seed restores its pending review.
        store.prune_services(["Cloudflare"])
        self.assertIsNone(store.incident_status(first["incident_key"]))
        self.assertEqual(await review.seed_demo_review(), first["review_id"])
        self.assertIsNotNone(store.incident_status(first["incident_key"]))
        self.assertEqual(await review.list_reviews(), [first])

        await review.resolve_review(
            first["review_id"], review.ReviewDecision(action="approve", reason="Testing demo delivery"), self.sender,
        )
        self.assertTrue(self.sender.await_args.args[1])
        second = await review.seed_demo_review()
        overview = await review.review_overview()
        self.assertNotEqual(second, first["review_id"])
        self.assertEqual(overview["reviews"][0]["review_id"], second)
        self.assertEqual(overview["decisions"][0]["review_id"], first["review_id"])
        self.sender.assert_awaited_once()

    async def test_poll_routes_after_verification_and_delivers_unheld_incidents(self):
        held = incident_item()
        routine = incident_item("ExampleCloud:2", global_impact=False, priority=False, severity="SEV4")
        for item in (held, routine):
            self.save_incident(item)
        settings = Settings(services=[], human_review={"enabled": True})

        async def route(state):
            next_step = agents._required_next(state)
            return Command(goto=END if next_step == "finish" else next_step)

        async def watcher(state):
            return Command(goto="orchestrator", update={"reports": [held, routine]})

        async def triage(state):
            return Command(goto="orchestrator", update={"triage": [held, routine]})

        async def verify(state):
            return Command(goto="orchestrator", update={"verification": [held["verification"]]})

        with (
            patch.multiple(agents, orchestrator=route, status_watcher=watcher, triage=triage, impact_verifier=verify),
            patch.object(agents, "get_settings", return_value=settings),
            patch.object(agents, "_send_incident_items", self.sender),
            patch.object(agents, "trace_config", return_value={"callbacks": []}),
            tracing_context(enabled=False),
        ):
            with patch.object(agents, "team", agents.build_graph()):
                result = await agents.run_incident_alert([held, routine], dry_run=True)

        self.assertIn("verification", result)
        self.sender.assert_awaited_once_with([routine], True)
        pending, = await review.list_reviews()
        self.assertEqual(pending["incident_key"], held["key"])
        self.assertEqual(pending["vendor_updates"], held["updates"])
        self.assertEqual(pending["review_id"], result["pending_reviews"][held["key"]])

        approved = await review.resolve_review(
            pending["review_id"], review.ReviewDecision(action="approve", reason="Confirmed independently"), self.sender
        )
        self.assertEqual(approved["emails"], self.sender.return_value)
        self.sender.assert_awaited_with([held], True)
        self.assertEqual(await review.list_reviews(), [])

    async def test_edit_and_suppress_resume_independently_and_cannot_replay(self):
        first = incident_item()
        second = incident_item("ExampleCloud:2")
        for item in (first, second):
            self.save_incident(item)
        ids = await review.queue_reviews([first, second], False, self.sender)
        self.assertEqual(len(await review.list_reviews()), 2)

        edit = review.ReviewDecision(action="edit", severity="SEV3", global_impact=False, reason="Brazil only")
        await review.resolve_review(ids[first["key"]], edit, self.sender)
        sent, dry_run = self.sender.await_args.args
        self.assertFalse(dry_run)
        self.assertEqual((sent[0]["severity"], sent[0]["global_impact"], sent[0]["priority"]), ("SEV3", False, False))
        self.assertEqual(sent[0]["summary"], "Brazil only")
        with store.connect() as conn:
            row = conn.execute("SELECT severity, global_impact, priority FROM incidents WHERE key = ?", (first["key"],))
            self.assertEqual(tuple(row.fetchone()), ("SEV3", 0, 0))

        remaining, = await review.list_reviews()
        self.assertEqual(remaining["incident_key"], second["key"])
        suppress = review.ReviewDecision(action="suppress", reason="Duplicate")
        result = await review.resolve_review(ids[second["key"]], suppress, self.sender)
        self.assertEqual(result["outcome"], "suppressed")
        with self.assertRaises(review.ReviewError):
            await review.resolve_review(ids[first["key"]], edit, self.sender)
        self.assertEqual(self.sender.await_count, 1)

    async def test_resolved_or_escalated_since_queuing_is_not_sent(self):
        for changes in ({"status": "resolved"}, {"impact": "critical"}):
            with self.subTest(changes=changes):
                item = incident_item()
                self.save_incident(item)
                ids = await review.queue_reviews([item], False, self.sender)
                self.save_incident(item, **changes)
                result = await review.resolve_review(
                    ids[item["key"]], review.ReviewDecision(action="approve", reason="Approved"), self.sender
                )
                self.assertIn("stale", result["outcome"])
        self.sender.assert_not_awaited()

    async def test_duplicate_approval_cannot_retry_an_in_progress_or_failed_delivery(self):
        item = incident_item()
        self.save_incident(item)
        ids = await review.queue_reviews([item], False, self.sender)
        review_id = ids[item["key"]]
        decision = review.ReviewDecision(action="approve", reason="Confirmed")
        started = asyncio.Event()
        release = asyncio.Event()

        async def fail_delivery(items, dry_run):
            started.set()
            await release.wait()
            raise RuntimeError("Simulated delivery error")

        self.sender.side_effect = fail_delivery
        task = asyncio.create_task(review.resolve_review(review_id, decision, self.sender))
        try:
            await asyncio.wait_for(started.wait(), timeout=3)
            with self.assertRaisesRegex(review.ReviewError, "already being processed"):
                await review.resolve_review(review_id, decision, self.sender)
        finally:
            release.set()
            with self.assertRaisesRegex(RuntimeError, "Simulated delivery error"):
                await task

        with self.assertRaisesRegex(review.ReviewError, "not waiting"):
            await review.resolve_review(review_id, decision, self.sender)
        self.sender.assert_awaited_once()
