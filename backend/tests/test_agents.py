"""Agent graph end-to-end through the API: routing, scheduling proposals and human
confirmation, analytics, knowledge, guardrails, LLM fallback, auditing."""

import json
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.types import utcnow
from app.llm import get_llm
from app.llm.mock import MockLLMProvider
from app.main import app
from app.modules.agents.models import AgentProposal
from app.modules.agents.nlp import route_by_rules
from app.modules.analytics import service as analytics
from app.modules.patients.models import Patient
from app.modules.scheduling.models import Appointment, Provider
from tests.conftest import future_weekday_at, make_user, requires_postgres

CHAT = "/api/v1/agents/chat"
EVAL = json.loads(
    (Path(__file__).parents[1] / "evals" / "agent_eval.json").read_text(encoding="utf-8")
)


class StructuredFake(MockLLMProvider):
    """Mock that *does* support structured output, returning canned JSON per schema."""

    def __init__(self, replies: dict[str, dict]) -> None:
        super().__init__()
        self.replies = replies
        self.json_calls: list[str] = []

    @property
    def supports_structured_output(self) -> bool:
        return True

    def complete_json(self, messages, schema):
        self.json_calls.append(schema["title"])
        return self.replies[schema["title"]]


@pytest.fixture
def use_llm():
    def install(llm):
        app.dependency_overrides[get_llm] = lambda: llm
        return llm

    yield install
    app.dependency_overrides.pop(get_llm, None)


@pytest.fixture
def clinic(db):
    providers = {
        "rao": Provider(
            full_name="Dr. Anika Rao", specialty="Family Medicine", department="Primary Care"
        ),
        "huang": Provider(
            full_name="Dr. Victor Huang", specialty="Dermatology", department="Specialty"
        ),
        "nasser": Provider(
            full_name="Dr. Leila Nasser", specialty="Cardiology", department="Specialty"
        ),
    }
    people = [
        ("Maya", "Okafor", "MRN-AG000001"),
        ("Liam", "Okafor", "MRN-AG000002"),
        ("Maya", "Silva", "MRN-AG000003"),
    ]
    patients = {
        mrn: Patient(mrn=mrn, first_name=first, last_name=last, date_of_birth=date(1990, 1, 1))
        for first, last, mrn in people
    }
    db.add_all([*providers.values(), *patients.values()])
    db.commit()
    return providers, patients


def ask(client, headers, message):
    resp = client.post(CHAT, json={"message": message}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def day_iso(days_ahead=7):
    return future_weekday_at(10, days_ahead=days_ahead).date().isoformat()


# ------------------------------------------------------------- scheduling
def test_availability_answer_uses_no_model(client, staff_headers, clinic):
    body = ask(client, staff_headers, f"Is Dr Rao free on {day_iso()}?")
    assert body["intent"] == "availability" and body["route_source"] == "rules"
    assert body["status"] == "answered"
    assert "Dr. Anika Rao has 16 free 30-minute slots" in body["reply"]
    assert body["llm_calls"] == 0
    assert [t["node"] for t in body["trace"]] == ["guard", "route", "scheduling"]


def test_booking_needs_human_confirmation(client, db, staff_headers, clinic):
    before = db.scalar(select(func.count(Appointment.id)))
    body = ask(client, staff_headers, f"Book Maya Okafor with Dr Rao on {day_iso()} at 10:30")
    assert body["status"] == "needs_confirmation"
    proposal = body["proposal"]
    assert proposal["status"] == "pending"
    assert (
        "Maya Okafor (MRN-AG000001)" in proposal["summary"]
        and "10:30–11:00 UTC" in proposal["summary"]
    )
    assert db.scalar(select(func.count(Appointment.id))) == before  # nothing booked yet

    confirmed = client.post(
        f"/api/v1/agents/proposals/{proposal['id']}/confirm", headers=staff_headers
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    appt = db.get(Appointment, __import__("uuid").UUID(confirmed.json()["appointment_id"]))
    assert appt is not None and appt.start_at.hour == 10 and appt.start_at.minute == 30

    again = client.post(f"/api/v1/agents/proposals/{proposal['id']}/confirm", headers=staff_headers)
    assert again.status_code == 409  # can't confirm twice


def test_reject_then_confirm_is_refused(client, staff_headers, clinic):
    pid = ask(client, staff_headers, f"Book MRN-AG000002 with Dr Rao on {day_iso()} at 11am")[
        "proposal"
    ]["id"]
    assert (
        client.post(f"/api/v1/agents/proposals/{pid}/reject", headers=staff_headers).json()[
            "status"
        ]
        == "rejected"
    )
    assert (
        client.post(f"/api/v1/agents/proposals/{pid}/confirm", headers=staff_headers).status_code
        == 409
    )


def test_only_the_owner_can_decide(client, db, staff_headers, clinic):
    pid = ask(client, staff_headers, f"Book MRN-AG000002 with Dr Rao on {day_iso()} at 11am")[
        "proposal"
    ]["id"]
    make_user(
        db,
        "other@test.example",
        __import__("app.modules.identity.models", fromlist=["Role"]).Role.STAFF,
    )
    other = client.post(
        "/api/v1/auth/login", json={"email": "other@test.example", "password": "Test-Password-123"}
    )
    headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert (
        client.post(f"/api/v1/agents/proposals/{pid}/confirm", headers=headers).status_code == 404
    )


def test_expired_proposal_cannot_be_confirmed(client, db, staff_headers, clinic):
    pid = ask(client, staff_headers, f"Book MRN-AG000002 with Dr Rao on {day_iso()} at 11am")[
        "proposal"
    ]["id"]
    proposal = db.get(AgentProposal, __import__("uuid").UUID(pid))
    proposal.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    resp = client.post(f"/api/v1/agents/proposals/{pid}/confirm", headers=staff_headers)
    assert resp.status_code == 422 and "expired" in resp.json()["detail"]
    db.expire_all()
    assert db.get(AgentProposal, proposal.id).status.value == "expired"


def test_slot_taken_before_confirmation_fails_safely(client, db, staff_headers, clinic):
    providers, patients = clinic
    day = day_iso()
    pid = ask(client, staff_headers, f"Book MRN-AG000001 with Dr Rao on {day} at 14:00")[
        "proposal"
    ]["id"]
    # Meanwhile someone books that slot manually for another patient
    taken = client.post(
        "/api/v1/appointments",
        headers=staff_headers,
        json={
            "patient_id": str(patients["MRN-AG000002"].id),
            "provider_id": str(providers["rao"].id),
            "start_at": f"{day}T14:00:00Z",
        },
    )
    assert taken.status_code == 201
    resp = client.post(f"/api/v1/agents/proposals/{pid}/confirm", headers=staff_headers)
    assert resp.status_code == 409
    db.expire_all()
    failed = db.get(AgentProposal, __import__("uuid").UUID(pid))
    assert failed.status.value == "failed" and "already has an appointment" in failed.error


def test_ambiguous_patient_offers_choices_that_work(client, staff_headers, clinic):
    body = ask(client, staff_headers, f"Book Maya with Dr Rao on {day_iso()} at 09:30")
    assert body["status"] == "needs_clarification"
    assert {o["label"].split(" · ")[1] for o in body["options"]} == {"MRN-AG000001", "MRN-AG000003"}
    follow_up = ask(client, staff_headers, body["options"][0]["message"])
    assert follow_up["status"] == "needs_confirmation"


def test_missing_time_offers_bookable_slots(client, staff_headers, clinic):
    body = ask(client, staff_headers, f"Book Liam Okafor with Dr. Victor Huang on {day_iso()}")
    assert body["status"] == "needs_clarification" and len(body["options"]) == 8
    assert body["options"][0]["message"].startswith("Book MRN-AG000002 with Dr. Victor Huang on ")
    assert (
        ask(client, staff_headers, body["options"][0]["message"])["status"] == "needs_confirmation"
    )


def test_busy_time_suggests_nearest_free_times(client, staff_headers, clinic):
    day = day_iso()
    first = ask(client, staff_headers, f"Book MRN-AG000001 with Dr Rao on {day} at 10:00")[
        "proposal"
    ]["id"]
    client.post(f"/api/v1/agents/proposals/{first}/confirm", headers=staff_headers)
    body = ask(client, staff_headers, f"Book MRN-AG000002 with Dr Rao on {day} at 10:00")
    assert body["status"] == "needs_clarification"
    assert "clinician already has an appointment" in body["reply"]
    assert body["options"] and all("10:00" not in o["label"] for o in body["options"])


@pytest.mark.parametrize(
    ("message_fmt", "expected_reply"),
    [
        (
            "Book MRN-AG000001 with Dr Zebra on {day} at 10:00",
            "couldn't find a clinician matching 'Zebra'",
        ),
        ("Book MRN-AG000001 with Dr Rau on {day} at 10:00", "Ready to book"),  # typo tolerated
        ("Book MRN-AG000001 with the skin doctor on {day} at 10:00", "Dr. Victor Huang"),
        ("Book MRN-AG000001 with Dr Rao on {saturday} at 10:00", "closed on"),
    ],
)
def test_clinician_resolution_and_weekends(
    client, staff_headers, clinic, message_fmt, expected_reply
):
    saturday = future_weekday_at(10).date()
    while saturday.weekday() != 5:
        saturday += timedelta(days=1)
    body = ask(
        client, staff_headers, message_fmt.format(day=day_iso(), saturday=saturday.isoformat())
    )
    assert expected_reply in body["reply"]


def test_clinician_role_can_check_but_not_book(client, provider_headers, clinic):
    assert ask(client, provider_headers, f"Is Dr Rao free on {day_iso()}?")["status"] == "answered"
    body = ask(client, provider_headers, f"Book MRN-AG000001 with Dr Rao on {day_iso()} at 10:00")
    assert body["status"] == "refused" and body["proposal"] is None


# ---------------------------------------------------- analytics/knowledge
def test_analytics_uses_the_vetted_metric_functions(client, db, staff_headers, clinic):
    body = ask(client, staff_headers, "What's the no-show rate over the last 30 days?")
    assert body["intent"] == "analytics" and body["llm_calls"] == 0
    assert body["table"]["columns"] == ["Metric", "Value"]
    expected = analytics.outcome_rates(db, utcnow(), 30)
    assert f"{expected.counts.no_show} no-shows" in body["reply"]

    totals = ask(client, staff_headers, "How many patients are registered?")
    assert totals["reply"].startswith("3 registered patients and 3 active clinicians")


def test_knowledge_questions_go_to_rag_with_sources(client, staff_headers, knowledge, use_llm):
    use_llm(MockLLMProvider())
    body = ask(client, staff_headers, "Which payment methods do you accept?")
    assert body["intent"] == "knowledge" and body["status"] == "answered"
    assert body["sources"] and body["sources"][0]["document_slug"] == "billing-and-insurance"


def test_clinical_questions_are_refused_before_any_agent(client, staff_headers, clinic, use_llm):
    spy = use_llm(StructuredFake({}))
    body = ask(client, staff_headers, "What dose of ibuprofen should I take?")
    assert (body["intent"], body["route_source"], body["status"]) == (
        "refused",
        "guardrail",
        "refused",
    )
    assert body["llm_calls"] == 0 and spy.json_calls == []
    assert [t["node"] for t in body["trace"]] == ["guard"]


@pytest.mark.parametrize(
    ("message", "reply_start", "columns"),
    [
        ("How many appointments do we have today?", "Today (", ["Status", "Count"]),
        (
            "Who is the busiest clinician?",
            "Busiest clinician",
            ["Clinician", "Utilization", "Booked hours"],
        ),
        ("Which clinician is quietest this week by utilisation?", "Quietest clinician", None),
        ("How many appointments are upcoming next week?", "", ["Date", "Scheduled"]),
    ],
)
def test_each_analytics_metric(client, staff_headers, clinic, message, reply_start, columns):
    body = ask(client, staff_headers, message)
    assert body["intent"] == "analytics" and body["status"] == "answered"
    assert body["reply"].startswith(reply_start)
    if columns:
        assert body["table"]["columns"] == columns


def test_unmatched_analytics_question_lists_capabilities(client, staff_headers, clinic):
    body = ask(client, staff_headers, "Show me the stats on parking revenue")
    assert body["intent"] == "analytics" and body["status"] == "no_answer"
    assert "I can report on" in body["reply"]


@requires_postgres
def test_two_simultaneous_confirms_book_exactly_once(client, db, staff_headers, clinic):
    """The proposal row lock (FOR UPDATE) serialises confirmations."""
    from app.core.database import SessionLocal
    from app.core.errors import ConflictError
    from app.modules.agents import service as agents
    from app.modules.identity.models import User

    pid = ask(client, staff_headers, f"Book MRN-AG000001 with Dr Rao on {day_iso()} at 15:00")
    proposal_id = __import__("uuid").UUID(pid["proposal"]["id"])
    owner_id = db.scalar(select(AgentProposal.created_by_id).where(AgentProposal.id == proposal_id))
    barrier, results = threading.Barrier(2), []

    def confirm():
        with SessionLocal() as session:
            user = session.get(User, owner_id)
            barrier.wait()
            try:
                agents.confirm_proposal(session, proposal_id, user)
                results.append("confirmed")
            except ConflictError:
                results.append("conflict")

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(results) == ["confirmed", "conflict"]
    assert db.scalar(select(func.count(Appointment.id))) == 1
    # The DB exclusion constraint alone would also stop a second appointment; the lock's
    # job is the proposal record: without it the loser would overwrite "confirmed" with
    # "failed" on a proposal that did book.
    db.expire_all()
    assert db.get(AgentProposal, proposal_id).status.value == "confirmed"


# ------------------------------------------------------------ LLM fallback
def test_llm_routes_only_when_rules_are_unsure(client, staff_headers, clinic, use_llm):
    spy = use_llm(StructuredFake({"RouteChoice": {"intent": "unsupported"}}))
    body = ask(client, staff_headers, "tell me a joke")
    assert (body["intent"], body["route_source"], body["llm_calls"]) == ("unsupported", "llm", 1)
    ask(client, staff_headers, f"Is Dr Rao free on {day_iso()}?")
    assert spy.json_calls == ["RouteChoice"]  # the clear request needed no model call


def test_llm_fills_only_missing_booking_fields(client, staff_headers, clinic, use_llm):
    fields = {"patient": "maya okafor", "clinician": None, "date_phrase": None, "time_phrase": None}
    spy = use_llm(StructuredFake({"BookingFields": fields}))
    body = ask(
        client,
        staff_headers,
        f"could u squeeze maya okafor in with the skin doctor on {day_iso()} at 2pm",
    )
    assert body["status"] == "needs_confirmation", body
    assert "Maya Okafor (MRN-AG000001) with Dr. Victor Huang" in body["proposal"]["summary"]
    assert spy.json_calls == ["BookingFields"] and body["llm_calls"] == 1
    assert "LLM extraction filled: patient" in body["trace"][-1]["detail"]


def test_invalid_llm_output_is_ignored_not_trusted(client, staff_headers, clinic, use_llm):
    use_llm(StructuredFake({"BookingFields": {"patient": 12345}}))  # schema-invalid
    body = ask(
        client, staff_headers, f"could u squeeze maya okafor in with Dr Rao on {day_iso()} at 2pm"
    )
    assert body["status"] == "needs_clarification" and "Which patient" in body["reply"]


# ----------------------------------------------------------------- audit
def test_agent_audit_never_contains_the_message(client, staff_headers, admin_headers, clinic):
    ask(client, staff_headers, f"Book Maya Okafor with Dr Rao on {day_iso()} at 10:30")
    logs = client.get(
        "/api/v1/audit-logs", params={"action": "agent.run"}, headers=admin_headers
    ).json()
    assert len(logs) == 1
    assert set(logs[0]["detail"]) == {
        "intent",
        "route_source",
        "status",
        "llm_calls",
        "proposal_id",
    }
    assert "Okafor" not in json.dumps(logs)


# ------------------------------------------------------------ eval floor
def test_rule_router_accuracy_on_eval_set():
    """Rules alone (no model). Measured 2026-11-27: see docs/TESTING.md."""
    today = utcnow().date()
    cases = EVAL["routing"]
    correct = sum(route_by_rules(c["message"], today) == c["intent"] for c in cases)
    assert correct / len(cases) >= 0.80
