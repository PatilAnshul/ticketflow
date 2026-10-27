# Design notes

TicketFlow is one application with a React client and a FastAPI API. PostgreSQL is the source of truth for seat ownership. There is no queue, cache or separate reservation service to keep in sync.

## Boundaries

Routers handle HTTP and dependencies. Services start and finish transactions. Repositories hold queries reused across workflows. Models describe persistence; Pydantic schemas describe the public API. Expiration cleanup runs as a separate command against the same database.

## Data ownership

- A venue owns a seating layout. A show copies that layout into inventory with its own prices.
- A hold reserves all requested seats or none. It expires after five minutes by default.
- A booking keeps its original prices even if another show uses different prices.
- Cancellation deletes the booking, its hold, seat associations and payment attempts, then releases seats for resale. Notifications survive independently of deleted events.
- Prices use integer paise; timestamps use PostgreSQL `timestamptz` and UTC.
- Every request gets its own database session. Authentication uses a separate short session so business services can own their transaction boundaries.

The booking workflows use ordered row locks at PostgreSQL's default READ COMMITTED isolation. Expiration reads the database clock after waiting for locks; transaction-start time can be stale by then. Confirmation takes an advisory transaction lock for the user's idempotency key before looking up a previous attempt.

## Tradeoffs

We use pessimistic locks because users contend for the same scarce seats. READ COMMITTED is sufficient when each writer follows the same locking protocol. This is not a claim that the design fits every traffic level.

Catalogue edits are conservative: layouts are fixed after scheduling, event duration is fixed after shows exist, and a show's time and prices are fixed after its first reservation. Rescheduling with notifications and price adjustments would need a separate workflow.

The client polls rather than maintaining a WebSocket connection. Availability is a hint until a reservation succeeds; the database transaction makes the ownership guarantee.

Customer discovery and booking history paginate in SQL. The first admin catalogue is bounded to 100 events and the latest 100 shows/occupancy rows. Larger catalogues would need search and pagination there too.

The Python lockfile includes test tools in the container image. That makes reproduction straightforward at the cost of image size. The frontend uses a pnpm lockfile and explicitly permits esbuild's install hook.

This application uses simulated payments. It does not include email delivery, account recovery, email verification, MFA, ticket scanning or an anti-abuse layer. Public operation would need HTTPS, secure cookies, login throttling, monitoring, backups and a real payment reconciliation design. The Compose host ports bind to loopback for local use.

## Development phases

1. Schema, constraints and migrations.
2. Sessions, permissions and events.
3. Venues, seating layouts and scheduled shows.
4. Holds, expiration and real PostgreSQL contention tests.
5. Simulated payment, idempotency and cancellation.
6. React screens and API integration.
7. Analytics, operational setup and end-to-end checks.
8. Event creation shortcut, optional listing expiry and a persistent random-event schedule.
9. Permanent booking/event deletion, natural expiry and a private customer notification inbox.

## Automatic events

The generator owns one settings row. A due worker locks it with `SKIP LOCKED`, creates the event/show/inventory and advances the deadline in the same transaction. Another worker either skips or observes the new deadline. Manual generation takes that same lock and respects the live-event cap.

Generated venues are separate from curated venues. Creation locks the chosen venue and schedules after its last show, with a fifteen-minute gap. A generated listing expires at show end; editing its unreserved show recalculates that deadline. Generated events have one show to keep that rule unambiguous.

Expiration uses SQL predicates on reads plus periodic hard deletion. Pausing maintenance delays database removal and new events, but cannot keep an expired listing visible. The next pass removes its graph and creates private customer notices. The catalogue polls every fifteen seconds.

## Requested deletion policy

The original retention approach was replaced: customer cancellation erases its transaction records, while event deletion/expiry removes the whole event graph. In-app notification snapshots are deliberately independent of that graph. Statistics describe surviving records rather than lifetime revenue. The released/cancelled columns remain for compatibility with old rows, which maintenance removes safely even if their seats have since been resold.
