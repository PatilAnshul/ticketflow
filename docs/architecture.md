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
    Worker[Maintenance / event generator] --> Services
    API --> Security[Session and role checks]
    Security --> PG
```

Authentication uses a short independent database session. Write services own their business transaction. Concurrent requests never share an AsyncSession.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : authenticates
    USERS ||--o{ EVENTS : creates
    USERS ||--o{ HOLDS : reserves
    USERS ||--o{ BOOKINGS : purchases
    USERS ||--o{ PAYMENTS : attempts
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o| GENERATOR_SETTINGS : configures
    VENUES ||--|{ SEATS : contains
    VENUES ||--o{ SHOWS : hosts
    EVENTS ||--o{ SHOWS : schedules
    SHOWS ||--|{ SHOW_SEATS : inventories
    SEATS ||--o{ SHOW_SEATS : priced_for_show
    SHOWS ||--o{ HOLDS : receives
    HOLDS ||--|{ HOLD_SEATS : includes
    SHOW_SEATS ||--o{ HOLD_SEATS : reserved
    HOLDS ||--o| BOOKINGS : converts
    BOOKINGS ||--|{ BOOKING_SEATS : includes
    SHOW_SEATS ||--o{ BOOKING_SEATS : sold
    HOLDS ||--o{ PAYMENTS : attempts
    BOOKINGS o|--o| PAYMENTS : confirmed_by
```

Inventory tracks current seat ownership; associations snapshot the seats and prices for existing holds/bookings. Current cancellation policy deletes cancelled transactions. Notification rows have only a user foreign key, so an event's removal cannot erase the message explaining its cancellation.

## Invariants

| Rule | Enforcement |
| --- | --- |
| One inventory row per physical seat per show | Unique `(show_id, seat_id)` |
| The seat belongs to the show's venue | Composite foreign keys through `venue_id` |
| Associations refer to their hold/booking's show | Composite foreign keys through `show_id` |
| Inventory cannot be held and booked together | Check constraint on owner columns |
| One active sale per inventory row | Unique partial index where `released_at IS NULL` |
| One booking per hold | Unique `bookings.hold_id` |
| One stored payment per user/key | Unique `(user_id, idempotency_key)` |
| No duplicate seat in a hold or booking | Association primary/unique keys |
| Valid roles, states and amounts | Check constraints |

The released/cancelled/refund columns remain compatible with rows created under the original retention policy. Maintenance removes old cancelled bookings, with owner-guarded updates that preserve any later sale of their former seats.

## State transitions and deletion

```mermaid
stateDiagram-v2
    [*] --> ActiveHold: Seats available
    ActiveHold --> ActiveHold: Failed simulated payment
    ActiveHold --> ExpiredHold: Deadline reached
    ActiveHold --> ConfirmedBooking: Successful payment
    ConfirmedBooking --> DeletedBooking: Eligible cancellation
    DeletedBooking --> [*]: Seats free / refund receipt returned
    ExpiredHold --> [*]: Seats reusable
```

Hold state is still `active`, `expired` or `confirmed`. A deadline overrides a stale stored active state. Failed payment leaves the hold active. Customer cancellation returns a simulated refund receipt and removes the booking, its payment attempts, hold and associations. Subsequent requests for that booking or hold return 404.

Event deletion removes all shows, inventory, holds, bookings, seat associations and payments for that event. Venues and physical seats remain reusable. Customer notices are inserted in the same transaction before the graph is removed; a failure rolls back deletion and notifications together. Confirmed customers and active hold owners each receive one notice, even if they have several bookings.

## Lock ordering

- Reservation: shared show lock, then inventory by UUID.
- Confirmation: user/key advisory lock, shared show lock, hold lock, then inventory by UUID.
- Customer cancellation: shared show lock, hold lock, booking lock, inventory by UUID.
- Event deletion: event lock, exclusive show locks by UUID, hold locks by UUID, booking locks by UUID, inventory locks by UUID.
- Hold cleanup: expired holds with `SKIP LOCKED`, then inventory by UUID. It never acquires a show lock.

Confirmation must not lock a hold and then wait for a show being deleted. The common show-before-hold order prevents that cycle. Admin catalogue writes lock a venue before its event/show; deletion never tries to acquire a venue afterward.

Services read `clock_timestamp()` after inventory lock waits. PostgreSQL's `now()` is fixed at transaction start and may be stale. At READ COMMITTED, a waiting row lock sees the committed version when acquired. All requested seats are validated before any hold is created.

## Idempotency and permanent removal

An advisory transaction lock serializes one user's key before a payment row exists. Matching retries return the same stored result. Changed hold/outcome returns 409. Separate keys serialize on the hold and cannot create a second booking.

After cancellation deletes that payment and hold, replay cannot recreate the purchase because the hold is gone. It returns 404. This is a deliberate consequence of the requested deletion policy, rather than lifetime retention of a payment audit record. All payments remain simulated.

## Expiry and the generator

An event expires at its explicit UTC deadline or after its final scheduled show ends. Drafts with no shows and no deadline remain. Public discovery and admin catalogues exclude expired events immediately through SQL predicates. The ten-second maintenance pass permanently removes their graph and creates expiry notices. It also purges legacy cancelled bookings.

The generator's checked singleton row stores interval, lead time, capacity, next/last run timestamps and administrator. One transaction locks it, creates event/show/inventory and advances its deadline. Two workers cannot claim one due run, and a restart does not cause a catch-up burst.

## Private notices

`/api/notifications` paginates only the signed-in user's notices and returns the unread count. Individual/read-all acknowledgements require CSRF protection. Notices contain the event description in their message, not foreign keys to removed records. They retain the explanation after deletion. The client polls every ten seconds and displays a header badge and banner; there is no email or external messaging dependency.

Recipients are selected by their booking/hold user IDs, independently of account role. Administrators acting as customers are included, even when cancelling their own event. The unread-only inbox query lets the header retrieve an unread notice even if a newer notice was already read. Actor-side deletion refreshes immediately; other incoming notices use the regular polling interval.
