# Architecture and data model

```mermaid
flowchart LR
    Browser[React + TypeScript] -->|Fetch + session cookie| Web[Vite / Nginx]
    Web -->|/api| API[FastAPI routers]
    API --> Services[Business services]
    API --> Queries[Read repositories]
    Services --> Queries
    Queries --> PG[(PostgreSQL)]
    Services --> PG
    Cleanup[Maintenance / event generator] --> Services
    API --> Security[Session and role checks]
    Security --> PG
```

Read endpoints use a short request session. A write service opens its own transaction. Authentication uses a separate session that closes before the workflow starts, avoiding an implicitly started transaction on the business session. Concurrent requests never share a database session.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : authenticates
    USERS ||--o{ EVENTS : creates
    USERS ||--o{ HOLDS : reserves
    USERS ||--o{ BOOKINGS : purchases
    USERS ||--o{ PAYMENTS : attempts
    USERS ||--o| GENERATOR_SETTINGS : configures
    VENUES ||--|{ SEATS : contains
    VENUES ||--o{ SHOWS : hosts
    EVENTS ||--o{ SHOWS : schedules
    SHOWS ||--|{ SHOW_SEATS : inventories
    SEATS ||--o{ SHOW_SEATS : copied_for_show
    SHOWS ||--o{ HOLDS : receives
    HOLDS ||--|{ HOLD_SEATS : includes
    SHOW_SEATS ||--o{ HOLD_SEATS : reserved_in_history
    HOLDS ||--o| BOOKINGS : converts
    BOOKINGS ||--|{ BOOKING_SEATS : includes
    SHOW_SEATS ||--o{ BOOKING_SEATS : sold_in_history
    HOLDS ||--o{ PAYMENTS : attempts
    BOOKINGS o|--o| PAYMENTS : confirmed_by
```

`show_seats` is current inventory; `hold_seats` and `booking_seats` preserve associations and price snapshots. Inventory's hold and booking pointers are mutually exclusive. A stale hold pointer is harmless because availability checks the referenced hold's status and deadline.

## Invariants

| Rule | Enforcement |
| --- | --- |
| One inventory row per physical seat per show | Unique `(show_id, seat_id)` |
| A seat belongs to the show's venue | Composite foreign keys through `venue_id` |
| Seat associations refer to the same show as their hold/booking | Composite foreign keys through `show_id` |
| Inventory cannot be held and booked simultaneously | Check constraint on owner columns |
| One active sale per inventory row | Unique partial index on `booking_seats.inventory_id WHERE released_at IS NULL` |
| One booking per hold | Unique `bookings.hold_id` |
| One payment result per user and idempotency key | Unique `(user_id, idempotency_key)` |
| No duplicate seat inside one hold or booking | Association primary/unique keys |
| Valid persisted roles, states and amounts | Check constraints |

Services maintain the link between current inventory and historical associations within one transaction. Constraints reject a second active sale; they do not implement the entire workflow. Direct SQL writers still need to respect business transitions. Schedule overlap is a service rule protected by a venue lock, rather than a range exclusion constraint.

## State transitions

```mermaid
stateDiagram-v2
    [*] --> ActiveHold: All seats available
    ActiveHold --> ActiveHold: Failed simulated payment
    ActiveHold --> ExpiredHold: Database deadline reached
    ActiveHold --> ConfirmedBooking: Successful payment / one transaction
    ConfirmedBooking --> CancelledBooking: Before cancellation cutoff
    CancelledBooking --> [*]: Seats released / simulated refund complete
    ExpiredHold --> [*]: Seats reusable
```

Stored hold states are `active`, `expired` and `confirmed`. An active row past its deadline is treated as expired before cleanup updates that column. Booking states are `confirmed` and `cancelled`; payment outcomes are `success` and `failed`. A failed payment has no booking ID. Refund amount and cancellation time live on the booking because this simulation completes the full refund atomically with cancellation.

## Lock ordering

Reservation takes a shared show lock, then inventory locks by UUID. Confirmation takes the idempotency advisory lock, hold lock, shared show lock, then inventory locks by UUID. Cancellation locks its booking, takes the shared show lock and locks inventory by UUID. Cleanup locks expired holds with `SKIP LOCKED`, then current inventory pointers in UUID order; it never acquires a show lock.

These paths do not acquire each other's parent locks in reverse order. Show cancellation takes an exclusive show lock, then checks committed holds/bookings without locking them. It waits for in-flight reservations and confirmations to finish before deciding whether cancellation is allowed.

After waiting for inventory locks, services read `clock_timestamp()`. PostgreSQL's `now()` is fixed at transaction start and can be too old after a wait. At READ COMMITTED, a waiting `SELECT ... FOR UPDATE` sees the committed inventory version when it obtains the lock. All seats are checked before a hold is written. A conflict rolls back the whole transaction.

## Payment retries

The advisory lock is scoped to a hash of user ID and key. It serializes requests before a payment row exists; a unique constraint alone would detect a second insert too late to return a clean replay. A hash collision only serializes unrelated requests briefly and cannot mix their stored results.

The stored hold ID and outcome form the request identity. Reusing a key for a different request returns 409. A matching retry returns the same payment and booking IDs, even if that booking was later cancelled. Separate keys for one hold serialize on the hold row; only the first success can confirm it.

A real gateway needs a durable payment-intent lifecycle, external idempotency, verified webhooks and reconciliation. Database locks should be released before waiting for any gateway call.

## Listing expiry and the generator

Events have an optional UTC `expires_at` and a flag marking generated entries. Public discovery requires `published=true` and a future or absent expiry. Reservation enforces the same deadline; existing bookings and show links remain readable after expiry. Maintenance marks expired entries unpublished without deleting their history.

`generator_settings` is a checked singleton with enablement, interval, lead time, capacity, next/last run timestamps, a generated counter and the configuring administrator. A transaction locks this row before creating an event, show and seat inventory. The next due timestamp commits with those rows. There is no dependency on a process-local scheduler clock, and two workers cannot claim one due run.
