# Design notes

TicketFlow is one application with a React client and a FastAPI API. PostgreSQL is the source of truth for seat ownership. There is no queue, cache or separate reservation service to keep in sync.

## Boundaries

Routers handle HTTP and dependencies. Services start and finish transactions. Repositories hold queries reused across workflows. Models describe persistence; Pydantic schemas describe the public API. Expiration cleanup runs as a separate command against the same database.

## Before writing the workflows

- A venue owns a seating layout. A show copies that layout into inventory with its own prices.
- A hold reserves all requested seats or none. It expires after five minutes by default.
- A booking keeps its original prices even if another show uses different prices.
- A cancelled booking stays in history. Its seat associations get a release timestamp so those seats can be sold again.
- Prices use integer paise; timestamps use PostgreSQL `timestamptz` and UTC.
- Every request gets its own database session. Authentication uses a separate short session so business services can own their transaction boundaries.

The booking workflows use ordered row locks at PostgreSQL's default READ COMMITTED isolation. Expiration reads the database clock after waiting for locks; transaction-start time can be stale by then. Confirmation takes an advisory transaction lock for the user's idempotency key before looking up a previous attempt.

## Phases

1. Schema, constraints and migrations.
2. Sessions, permissions and events.
3. Venues, seating layouts and scheduled shows.
4. Holds, expiration and real PostgreSQL contention tests.
5. Simulated payment, idempotency and cancellation.
6. React screens and API integration.
7. Analytics, operational setup and end-to-end checks.
