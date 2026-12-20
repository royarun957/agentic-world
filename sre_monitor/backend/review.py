"""Persistent, per-incident human review for proposed global alerts."""

import argparse
import asyncio
import fcntl
import json
from collections.abc import Awaitable, Callable
from contextlib import aclosing, contextmanager
from typing import Literal, TypedDict
from uuid import UUID, uuid4

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context
from pydantic import BaseModel, field_validator, model_validator

from . import store
from .settings import PROJECT_DIR, get_settings
from .sources import RESOLVED_STATUSES, Incident

SendItems = Callable[[list[dict], bool], Awaitable[list[dict]]]
REVIEW_REASON = "Proposed global impact lacks independent corroboration."
DEMO_FIXTURE = PROJECT_DIR / "tests" / "fixtures" / "human_review_demo.json"


class ReviewError(ValueError):
    pass


class ReviewDecision(BaseModel):
    action: Literal["approve", "edit", "suppress"]
    reason: str
    severity: Literal["SEV1", "SEV2", "SEV3", "SEV4"] | None = None
    global_impact: bool | None = None

    @field_validator("reason")
    @classmethod
    def require_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A review reason is required.")
        return value.strip()

    @model_validator(mode="after")
    def validate_edit(self):
        has_edit = self.severity is not None or self.global_impact is not None
        if self.action == "edit" and not has_edit:
            raise ValueError("An edit needs a severity or scope.")
        if self.action != "edit" and has_edit:
            raise ValueError("Severity and scope only apply to edits.")
        return self


class ReviewState(TypedDict, total=False):
    item: dict
    dry_run: bool
    decision: dict
    outcome: str
    emails: list[dict]


def needs_review(item: dict) -> bool:
    return bool(
        item["global_impact"]
        and item["status"] not in RESOLVED_STATUSES
        and not (item["severity"] == "SEV1" and item["impact"] == "critical")
        and not (item.get("verification") or {}).get("global_evidence")
    )


def _checkpoint_path():
    return store.DATA_DIR / "reviews.sqlite"


def _thread_config(review_id: str) -> dict:
    return {"configurable": {"thread_id": review_id}}


def _review_packet(item: dict, dry_run: bool) -> dict:
    return {
        "why": REVIEW_REASON,
        "incident_key": item["key"],
        "service": item["service"],
        "title": item["title"],
        "status": item["status"],
        "vendor_impact": item["impact"],
        "vendor_link": item["link"],
        "vendor_updates": item["updates"],
        "watcher_summary": item["summary"],
        "affected": item["affected"],
        "proposed_severity": item["severity"],
        "proposed_scope": "global",
        "triage_rationale": item["rationale"],
        "verification": item.get("verification"),
        "dry_run": dry_run,
    }


def _build_review_graph(saver: AsyncSqliteSaver, send_items: SendItems):
    def human_review(state: ReviewState) -> dict:
        answer = interrupt(_review_packet(state["item"], state["dry_run"]))
        return {"decision": ReviewDecision.model_validate(answer).model_dump()}

    async def apply_review(state: ReviewState) -> dict:
        item = dict(state["item"])
        decision = ReviewDecision.model_validate(state["decision"])
        dry_run = state["dry_run"] or get_settings().email.dry_run
        audit = f"{item['key']}: {decision.action} — {decision.reason}"
        if decision.action == "suppress":
            store.log("Human Review", "decision", audit)
            return {"outcome": "suppressed", "emails": []}

        current = store.incident_status(item["key"])
        if current is None or current["status"] in RESOLVED_STATUSES or current["impact"] != item["impact"]:
            store.log("Human Review", "decision", f"{audit} (not sent: incident closed, removed, or impact changed)")
            return {"outcome": "stale; no notifications sent", "emails": []}

        if decision.action == "edit":
            if decision.severity is not None:
                item["severity"] = decision.severity
            if decision.global_impact is not None and decision.global_impact != item["global_impact"]:
                item["global_impact"] = decision.global_impact
                # The original Watcher copy may contradict a human scope correction.
                item["summary"] = decision.reason
                item["affected"] = []
            item["priority"] = item["global_impact"] or item["severity"] == "SEV1"
            item["rationale"] = f"Human review: {decision.reason}"
            if not dry_run:
                store.save_triage([item])

        store.log("Human Review", "decision", audit)
        emails = await send_items([item], dry_run)
        return {"outcome": "notification processing completed", "emails": emails, "dry_run": dry_run}

    graph = StateGraph(ReviewState)
    graph.add_node("human_review", human_review)
    graph.add_node("apply_review", apply_review)
    graph.add_edge(START, "human_review")
    graph.add_edge("human_review", "apply_review")
    graph.add_edge("apply_review", END)
    return graph.compile(checkpointer=saver)


async def queue_reviews(items: list[dict], dry_run: bool, send_items: SendItems) -> dict[str, str]:
    store.DATA_DIR.mkdir(exist_ok=True)
    pending = {}
    async with AsyncSqliteSaver.from_conn_string(str(_checkpoint_path())) as saver:
        graph = _build_review_graph(saver, send_items)
        for item in items:
            review_id = uuid4().hex
            await graph.ainvoke({"item": item, "dry_run": dry_run}, _thread_config(review_id))
            pending[item["key"]] = review_id
            store.log("Human Review", "pending", f"{item['key']}: awaiting review {review_id}")
    return pending


def _recorded_decision(review_id: str, values: ReviewState, updated_at: str) -> dict:
    item = values["item"]
    decision = ReviewDecision.model_validate(values["decision"])
    notifications = values.get("emails", [])
    outcome = values.get("outcome")
    approved = outcome == "notification processing completed"
    return {
        "review_id": review_id,
        "incident_key": item["key"],
        "title": item["title"],
        "service": item["service"],
        "vendor_impact": item["impact"],
        "action": decision.action,
        "reason": decision.reason,
        "dry_run": values["dry_run"],
        "updated_at": updated_at,
        "outcome": outcome,
        "proposed_severity": item["severity"],
        "proposed_global_impact": item["global_impact"],
        "reviewed_severity": (decision.severity or item["severity"]) if approved else None,
        "reviewed_global_impact": (
            decision.global_impact if decision.global_impact is not None else item["global_impact"]
        ) if approved else None,
        "notification_count": len(notifications),
        "notification_successes": sum(bool(message["sent"]) for message in notifications),
    }


async def review_overview(history_limit: int = 20) -> dict:
    if not _checkpoint_path().is_file():
        return {"reviews": [], "decisions": []}
    seen = set()
    pending = []
    decisions = []
    async with (
        AsyncSqliteSaver.from_conn_string(str(_checkpoint_path())) as saver,
        aclosing(saver.alist(None)) as records,
    ):
        async for record in records:
            review_id = record.config["configurable"]["thread_id"]
            if review_id in seen:
                continue
            seen.add(review_id)
            values = record.checkpoint["channel_values"]
            if "decision" in values:
                if len(decisions) < history_limit:
                    decisions.append(_recorded_decision(review_id, values, record.checkpoint["ts"]))
                continue
            for _, channel, interrupts in record.pending_writes or []:
                if channel == "__interrupt__":
                    pending.extend({"review_id": review_id, **entry.value} for entry in interrupts)
    return {"reviews": pending, "decisions": decisions}


async def list_reviews() -> list[dict]:
    return (await review_overview(history_limit=0))["reviews"]


@contextmanager
def _review_lock(review_id: str):
    """Prevent concurrent decisions from the CLI or dashboard."""
    directory = store.DATA_DIR / "review-locks"
    directory.mkdir(exist_ok=True)
    with (directory / review_id).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ReviewError(f"Review {review_id} is already being processed.") from exc
        yield


async def resolve_review(review_id: str, decision: ReviewDecision, send_items: SendItems) -> ReviewState:
    try:
        review_id = UUID(review_id).hex
    except ValueError as exc:
        raise ReviewError("Invalid review ID.") from exc
    if not _checkpoint_path().is_file():
        raise ReviewError("No reviews have been queued.")
    with _review_lock(review_id):
        async with AsyncSqliteSaver.from_conn_string(str(_checkpoint_path())) as saver:
            graph = _build_review_graph(saver, send_items)
            config = _thread_config(review_id)
            state = await graph.aget_state(config)
            if not state.interrupts:
                raise ReviewError(f"Review {review_id} is not waiting for a decision.")
            return await graph.ainvoke(Command(resume=decision.model_dump()), config)


async def seed_demo_review() -> str:
    """Queue the synthetic case in preview-only mode without polling or calling agents."""
    data = json.loads(DEMO_FIXTURE.read_text())
    incident = Incident(**data["incident"], created_at=store.utcnow())
    report = {**data["watcher"], "key": incident.key}
    verification = {**data["verification"], "key": incident.key}
    triage = {**data["triage"], "key": incident.key, "verification": verification}
    item = {
        **report, **triage, "kind": "new", "title": incident.name, "service": incident.service,
        "status": incident.status, "impact": incident.impact, "link": incident.link, "updates": incident.updates,
    }
    if not needs_review(item):
        raise ReviewError("The demo fixture no longer meets the human review rule.")

    async def no_delivery(items: list[dict], dry_run: bool) -> list[dict]:
        raise ReviewError("Seeding must pause before notification delivery.")

    store.DATA_DIR.mkdir(exist_ok=True)
    with _review_lock("demo-seed"), tracing_context(enabled=False):
        store.upsert_incident(incident)
        store.save_watch_reports([report])
        store.save_triage([triage])
        store.save_verifications([verification])
        for pending in await list_reviews():
            if pending["incident_key"] == incident.key and pending["dry_run"]:
                return pending["review_id"]
        return (await queue_reviews([item], True, no_delivery))[incident.key]


def main() -> None:
    parser = argparse.ArgumentParser(description="Review pending global incident alerts")
    parser.add_argument("--seed-demo", action="store_true", help="queue or re-use a synthetic dry-run review")
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("list", help="show pending reviews and the supporting evidence")
    for action in ("approve", "edit", "suppress"):
        command = commands.add_parser(action)
        command.add_argument("review_id")
        command.add_argument("--reason", required=True)
        if action == "edit":
            command.add_argument("--severity", choices=("SEV1", "SEV2", "SEV3", "SEV4"))
            command.add_argument("--scope", choices=("global", "regional"))
    args = parser.parse_args()
    if args.seed_demo and args.action:
        parser.error("--seed-demo cannot be combined with a review action")
    if args.seed_demo:
        try:
            review_id = asyncio.run(seed_demo_review())
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(f"Demo review {review_id} is pending in Human review (dry run).")
        return
    if args.action is None:
        parser.error("choose a review action or pass --seed-demo")
    if args.action == "list":
        print(json.dumps(asyncio.run(list_reviews()), ensure_ascii=False, indent=2))
        return
    from .agents import _send_incident_items

    try:
        scope = getattr(args, "scope", None)
        decision = ReviewDecision(
            action=args.action, reason=args.reason, severity=getattr(args, "severity", None),
            global_impact=None if scope is None else scope == "global",
        )
        result = asyncio.run(resolve_review(args.review_id, decision, _send_incident_items))
    except ValueError as exc:
        parser.error(str(exc))
    print(result["outcome"])
    for message in result["emails"]:
        print(f"{'OK' if message['sent'] else 'FAILED'}: {message['subject']}")


if __name__ == "__main__":
    main()
