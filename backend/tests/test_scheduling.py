from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import future_weekday_at

API = "/api/v1"


@pytest.fixture
def provider_id(client, admin_headers):
    resp = client.post(
        f"{API}/providers",
        headers=admin_headers,
        json={
            "full_name": "Dr. Test",
            "specialty": "Family Medicine",
            "department": "Primary Care",
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def _patient(client, headers, first="Ana"):
    resp = client.post(
        f"{API}/patients",
        headers=headers,
        json={"first_name": first, "last_name": "Test", "date_of_birth": "1990-01-01"},
    )
    return resp.json()["id"]


def _book(client, headers, patient_id, provider_id, start, minutes=30):
    return client.post(
        f"{API}/appointments",
        headers=headers,
        json={
            "patient_id": patient_id,
            "provider_id": provider_id,
            "start_at": start.isoformat(),
            "duration_minutes": minutes,
        },
    )


def test_book_and_fetch(client, staff_headers, provider_id):
    pid = _patient(client, staff_headers)
    start = future_weekday_at(10)
    resp = _book(client, staff_headers, pid, provider_id, start)
    assert resp.status_code == 201, resp.text
    appt = resp.json()
    assert appt["status"] == "scheduled"
    assert appt["patient"]["id"] == pid
    assert datetime.fromisoformat(appt["end_at"]) - datetime.fromisoformat(
        appt["start_at"]
    ) == timedelta(minutes=30)


def test_provider_double_booking_conflicts(client, staff_headers, provider_id):
    a, b = _patient(client, staff_headers, "A"), _patient(client, staff_headers, "B")
    start = future_weekday_at(10)
    assert _book(client, staff_headers, a, provider_id, start).status_code == 201
    clash = _book(client, staff_headers, b, provider_id, start + timedelta(minutes=15))
    assert clash.status_code == 409
    assert "provider" in clash.json()["detail"]


def test_patient_double_booking_conflicts(client, staff_headers, admin_headers, provider_id):
    other = client.post(
        f"{API}/providers",
        headers=admin_headers,
        json={"full_name": "Dr. Two", "specialty": "Derm", "department": "Specialty"},
    ).json()["id"]
    pid = _patient(client, staff_headers)
    start = future_weekday_at(11)
    assert _book(client, staff_headers, pid, provider_id, start).status_code == 201
    clash = _book(client, staff_headers, pid, other, start)
    assert clash.status_code == 409
    assert "patient" in clash.json()["detail"]


def test_back_to_back_is_allowed(client, staff_headers, provider_id):
    a, b = _patient(client, staff_headers, "A"), _patient(client, staff_headers, "B")
    start = future_weekday_at(13)
    assert _book(client, staff_headers, a, provider_id, start).status_code == 201
    # [13:00,13:30) and [13:30,14:00) touch but do not overlap (half-open intervals)
    assert (
        _book(client, staff_headers, b, provider_id, start + timedelta(minutes=30)).status_code
        == 201
    )


@pytest.mark.parametrize("case", ["past", "before_open", "after_close", "weekend", "naive"])
def test_business_rules(client, staff_headers, provider_id, case):
    pid = _patient(client, staff_headers)
    if case == "past":
        start = datetime.now(UTC) - timedelta(days=1)
    elif case == "before_open":
        start = future_weekday_at(7)
    elif case == "after_close":
        start = future_weekday_at(16, 45)  # 16:45 + 30 min ends after 17:00
    elif case == "weekend":
        start = future_weekday_at(10)
        while start.weekday() != 5:
            start += timedelta(days=1)
    else:
        resp = client.post(
            f"{API}/appointments",
            headers=staff_headers,
            json={"patient_id": pid, "provider_id": provider_id, "start_at": "2030-01-07T10:00:00"},
        )
        assert resp.status_code == 422
        return
    assert _book(client, staff_headers, pid, provider_id, start).status_code == 422


def test_cancel_frees_slot_and_terminal_states_locked(client, staff_headers, provider_id):
    a, b = _patient(client, staff_headers, "A"), _patient(client, staff_headers, "B")
    start = future_weekday_at(14)
    appt_id = _book(client, staff_headers, a, provider_id, start).json()["id"]

    resp = client.patch(
        f"{API}/appointments/{appt_id}/status", json={"status": "cancelled"}, headers=staff_headers
    )
    assert resp.status_code == 200 and resp.json()["status"] == "cancelled"

    assert _book(client, staff_headers, b, provider_id, start).status_code == 201

    again = client.patch(
        f"{API}/appointments/{appt_id}/status", json={"status": "completed"}, headers=staff_headers
    )
    assert again.status_code == 422


def test_provider_role_cannot_book(client, staff_headers, provider_headers, provider_id):
    pid = _patient(client, staff_headers)
    resp = _book(client, provider_headers, pid, provider_id, future_weekday_at(10))
    assert resp.status_code == 403


def test_availability_excludes_booked_slots(client, staff_headers, provider_id):
    pid = _patient(client, staff_headers)
    start = future_weekday_at(10)
    _book(client, staff_headers, pid, provider_id, start, minutes=60)
    resp = client.get(
        f"{API}/providers/{provider_id}/availability",
        params={"date": start.date().isoformat(), "slot_minutes": 30},
        headers=staff_headers,
    )
    assert resp.status_code == 200
    starts = {
        datetime.fromisoformat(s["start_at"]).hour * 60
        + datetime.fromisoformat(s["start_at"]).minute
        for s in resp.json()["slots"]
    }
    assert len(starts) == 16 - 2  # 09:00-17:00 in 30-min slots, minus 10:00 and 10:30
    assert 10 * 60 not in starts and 10 * 60 + 30 not in starts
    assert 9 * 60 + 30 in starts and 11 * 60 in starts


def test_list_filters(client, staff_headers, provider_id):
    pid = _patient(client, staff_headers)
    _book(client, staff_headers, pid, provider_id, future_weekday_at(9))
    _book(client, staff_headers, pid, provider_id, future_weekday_at(9, days_ahead=14))
    resp = client.get(f"{API}/appointments", params={"patient_id": pid}, headers=staff_headers)
    assert resp.json()["total"] == 2
    items = resp.json()["items"]
    assert items[0]["start_at"] < items[1]["start_at"]  # ordered by time


def test_booking_writes_audit_event(client, staff_headers, admin_headers, provider_id):
    pid = _patient(client, staff_headers)
    appt_id = _book(client, staff_headers, pid, provider_id, future_weekday_at(15)).json()["id"]
    logs = client.get(
        f"{API}/audit-logs", params={"action": "appointment.booked"}, headers=admin_headers
    ).json()
    assert [entry["entity_id"] for entry in logs] == [appt_id]
