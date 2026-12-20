import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from sre_monitor.backend import api, review, store
from sre_monitor.backend.sources import Incident
from sre_monitor.tests.test_review import incident_item


class ReviewDashboardTests(unittest.TestCase):
    def setUp(self):
        data_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(store, DATA_DIR=data_dir, DB_PATH=data_dir / "monitor.db", _initialised=False))
        self.sender = self.enterContext(patch.object(
            api, "_send_incident_items", new_callable=AsyncMock, return_value=[{"sent": True, "subject": "Preview"}],
        ))
        self.origin = "http://localhost:8100"
        self.client = self.enterContext(TestClient(api.app, base_url=self.origin, client=("127.0.0.1", 50000)))
        self.item = incident_item()
        store.upsert_incident(Incident(
            service=self.item["service"], incident_id="1", name=self.item["title"],
            status=self.item["status"], impact=self.item["impact"], link=self.item["link"], created_at=store.utcnow(),
        ))
        ids = asyncio.run(review.queue_reviews([self.item], True, self.sender))
        self.path = f"/api/reviews/{ids[self.item['key']]}"

    def submit(self, decision):
        return self.client.post(self.path, json=decision, headers={"Origin": self.origin})

    def test_edit_then_remove_from_dashboard_queue_without_replay(self):
        pending = self.client.get("/api/reviews").json()
        self.assertTrue(pending["can_submit"])
        self.assertEqual(pending["reviews"][0]["vendor_updates"], self.item["updates"])
        response = self.submit({"action": "edit", "reason": "Brazil only", "global_impact": False, "severity": "SEV3"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["dry_run"])
        self.assertEqual(response.json()["emails"], self.sender.return_value)
        sent, dry_run = self.sender.await_args.args
        self.assertTrue(dry_run)
        self.assertEqual((sent[0]["severity"], sent[0]["global_impact"]), ("SEV3", False))
        overview = self.client.get("/api/reviews").json()
        self.assertEqual(overview["reviews"], [])
        decision, = overview["decisions"]
        self.assertEqual((decision["action"], decision["reason"]), ("edit", "Brazil only"))
        self.assertEqual((decision["proposed_severity"], decision["proposed_global_impact"]), ("SEV2", True))
        self.assertEqual((decision["reviewed_severity"], decision["reviewed_global_impact"]), ("SEV3", False))
        self.assertEqual((decision["dry_run"], decision["notification_successes"]), (True, 1))
        self.assertEqual(self.submit({"action": "approve", "reason": "Retry"}).status_code, 409)
        self.sender.assert_awaited_once()

    def test_validation_does_not_consume_review_and_suppression_does_not_send(self):
        self.assertEqual(self.submit({"action": "edit", "reason": "No edit selected"}).status_code, 422)
        self.assertEqual(self.submit({"action": "approve", "reason": "  "}).status_code, 422)
        self.assertEqual(len(self.client.get("/api/reviews").json()["reviews"]), 1)
        suppressed = self.submit({"action": "suppress", "reason": "Duplicate"})
        self.assertEqual(suppressed.json()["outcome"], "suppressed")
        overview = self.client.get("/api/reviews").json()
        self.assertEqual(overview["reviews"], [])
        decision, = overview["decisions"]
        self.assertEqual((decision["action"], decision["reason"], decision["outcome"]), ("suppress", "Duplicate", "suppressed"))
        self.assertIsNone(decision["reviewed_severity"])
        self.assertEqual(decision["notification_count"], 0)
        self.sender.assert_not_awaited()

    def test_only_local_same_origin_requests_can_submit(self):
        decision = {"action": "approve", "reason": "Test"}
        self.assertEqual(self.client.post(self.path, json=decision).status_code, 403)
        self.assertEqual(self.client.post(
            self.path, json=decision, headers={"Origin": "https://other.example"},
        ).status_code, 403)
        with TestClient(api.app, base_url=self.origin, client=("192.0.2.1", 50000)) as remote:
            self.assertFalse(remote.get("/api/reviews").json()["can_submit"])
            self.assertEqual(remote.post(self.path, json=decision, headers={"Origin": self.origin}).status_code, 403)
        with TestClient(api.app, base_url="http://other.example", client=("127.0.0.1", 50000)) as aliased:
            self.assertEqual(aliased.post(
                self.path, json=decision, headers={"Origin": "http://other.example"},
            ).status_code, 403)
        self.sender.assert_not_awaited()
