# Database schema (Milestone 1)

Portable across SQLite (dev/tests) and PostgreSQL (M2+). Primary keys are UUIDv4
(non-enumerable in URLs, safe to generate in app code). Datetimes stored as UTC.

```mermaid
erDiagram
    users ||--o{ appointments : "created_by"
    patients ||--o{ appointments : has
    providers ||--o{ appointments : attends
    users {
        uuid id PK
        string email UK
        string full_name
        string hashed_password
        string role "admin|staff|provider"
        bool is_active
        datetime created_at
    }
    patients {
        uuid id PK
        string mrn UK "MRN-XXXXXXXX"
        string first_name
        string last_name "indexed"
        date date_of_birth
        string phone
        string email
        datetime created_at
        datetime updated_at
    }
    providers {
        uuid id PK
        string full_name
        string specialty
        string department
        bool is_active
        datetime created_at
    }
    appointments {
        uuid id PK
        uuid patient_id FK
        uuid provider_id FK
        datetime start_at
        datetime end_at "CHECK end_at > start_at"
        string status "scheduled|completed|cancelled|no_show"
        string visit_type
        string notes "admin notes, max 500"
        uuid created_by_id FK
        datetime created_at
        datetime updated_at
    }
    audit_logs {
        uuid id PK
        string actor_id
        string action "e.g. appointment.booked"
        string entity_type
        string entity_id
        json detail "never PHI values"
        datetime created_at
    }
```

## Indexes and why
| Index | Serves |
|---|---|
| `users.email` unique | login lookup, duplicate prevention |
| `patients.mrn` unique, `patients.last_name` | MRN lookup, name search/sort |
| `ix_appointments_provider_start (provider_id, start_at)` | overlap check + availability for a provider (equality column first, then range) |
| `ix_appointments_patient_start (patient_id, start_at)` | patient double-booking check, patient history |
| `appointments.status` | dashboard counts by status |
| `audit_logs.action`, `.entity_id`, `.created_at` | audit filtering, newest-first listing |

## Integrity rules
- `CHECK end_at > start_at` in the DB, not just in Python.
- FKs `ON DELETE RESTRICT`: a patient/provider with appointments cannot be hard-deleted
  (healthcare records are deactivated, not deleted).
- Enums stored as strings (`native_enum=False`) → adding a status needs no `ALTER TYPE`.
- Overlap prevention is enforced in the service under a provider row lock. **M2 option:**
  PostgreSQL exclusion constraint
  `EXCLUDE USING gist (provider_id WITH =, tstzrange(start_at, end_at) WITH &&) WHERE (status='scheduled')`
  for a database-level guarantee.

## Migrations
M1 uses `Base.metadata.create_all` (fine for an empty dev DB, cannot alter existing tables).
Alembic is introduced in M2.

## Planned tables
`knowledge_documents`, `knowledge_chunks (embedding vector(768))` (M4), `agent_runs` (M5),
`documents`, `extractions`, `tasks`, `workflow_rules` (M6).
