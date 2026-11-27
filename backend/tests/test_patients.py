import uuid
from datetime import date, timedelta

PATIENT = {
    "first_name": "Maya",
    "last_name": "Okafor",
    "date_of_birth": "1988-04-12",
    "phone": "+1-555-201-3344",
    "email": "maya.okafor@example.com",
}


def test_create_get_update_patient(client, staff_headers):
    created = client.post("/api/v1/patients", json=PATIENT, headers=staff_headers)
    assert created.status_code == 201
    patient = created.json()
    assert patient["mrn"].startswith("MRN-")

    got = client.get(f"/api/v1/patients/{patient['id']}", headers=staff_headers)
    assert got.status_code == 200 and got.json()["last_name"] == "Okafor"

    upd = client.patch(
        f"/api/v1/patients/{patient['id']}",
        json={"phone": "+1-555-000-1111"},
        headers=staff_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["phone"] == "+1-555-000-1111"
    assert upd.json()["first_name"] == "Maya"  # untouched fields preserved


def test_search_and_pagination(client, staff_headers):
    for first, last in [("Ana", "Silva"), ("Ben", "Silva"), ("Cara", "Novak")]:
        client.post(
            "/api/v1/patients",
            headers=staff_headers,
            json={**PATIENT, "first_name": first, "last_name": last, "email": None},
        )
    resp = client.get("/api/v1/patients", params={"q": "silv", "limit": 1}, headers=staff_headers)
    body = resp.json()
    assert body["total"] == 2
    assert len(body["items"]) == 1


def test_unknown_patient_404(client, staff_headers):
    resp = client.get(f"/api/v1/patients/{uuid.uuid4()}", headers=staff_headers)
    assert resp.status_code == 404


def test_future_birth_date_rejected(client, staff_headers):
    future = (date.today() + timedelta(days=1)).isoformat()
    resp = client.post(
        "/api/v1/patients", json={**PATIENT, "date_of_birth": future}, headers=staff_headers
    )
    assert resp.status_code == 422


def test_provider_role_can_read_but_not_write(client, provider_headers):
    assert client.get("/api/v1/patients", headers=provider_headers).status_code == 200
    assert (
        client.post("/api/v1/patients", json=PATIENT, headers=provider_headers).status_code == 403
    )


def test_update_audits_field_names_not_values(client, staff_headers, admin_headers):
    pid = client.post("/api/v1/patients", json=PATIENT, headers=staff_headers).json()["id"]
    client.patch(
        f"/api/v1/patients/{pid}", json={"phone": "+1-555-999-0000"}, headers=staff_headers
    )
    logs = client.get(
        "/api/v1/audit-logs", params={"action": "patient.updated"}, headers=admin_headers
    ).json()
    assert logs[0]["detail"] == {"fields": ["phone"]}
    assert "555-999" not in str(logs)
