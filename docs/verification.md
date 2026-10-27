# Verification record

Checked on 27 October 2026 with Python 3.12.14, PostgreSQL 18.4, Node 24.22.1 and pnpm 11.25.0. The Compose configuration targets Python 3.12, PostgreSQL 17 and Node 22. Local runtime files and credentials are ignored by Git.

Phase 7 checks, including the E-drive installation:

- 26 backend tests passed against real PostgreSQL.
- 6 frontend tests passed; TypeScript and the Vite production build passed.
- Alembic downgrade to base, upgrade to head and migration-drift check passed on the disposable test database.
- The HTTP smoke test passed through the API directly and through Vite's proxy: login, discovery, seats, hold, confirmation, idempotent replay, cancellation and logout.
- Browser checks covered login, event details, available/booked seats, a two-seat hold, checkout countdown/total, failed payment, successful retry, booking reference and refund after cancellation.
- A 390px mobile viewport showed working navigation and the admin occupancy dashboard without page overflow. The desktop landing page was inspected visually.

The concurrency suite uses twelve separate customers contending for one seat, six concurrent confirmations sharing a key, opposite input seat orders and expiration during a row-lock wait. A direct database test bypasses the service and verifies the partial unique index rejects a second active sale.

Docker is unavailable on the local machine. The Compose YAML structure was parsed, but an actual container build/start has not been run here. The GitHub Actions workflow contains that check and is opt-in through `ENABLE_HOSTED_CI` to respect the free-only requirement. Hosted runner billing allowances were unavailable through the connected permissions, so no hosted jobs were started.

These checks establish the tested behaviours. They are not load tests or performance benchmarks.

Final phase 8 verification from `E:\TicketFlow`:

- 35 backend tests passed against the E-drive PostgreSQL test database, including nine generator tests.
- 6 frontend tests and the TypeScript/Vite production build passed from the E-drive copy.
- Both migrations passed a downgrade-to-base/upgrade-to-head round trip and a drift check.
- The updated HTTP smoke test passed through Vite's proxy.
- Browser checks created a manual event with an expiry date, scheduled its show and price, generated a random event and enabled automatic additions. The maintenance log and dashboard counter verified a further automatic event without a manual request.
- The generator panel was inspected at 390px, and discovery was inspected at 1280px. Both stayed within their viewport widths. Screenshots are in `docs/screenshots/`.
- The local start/stop scripts were exercised. They start the API, Vite, maintenance and PostgreSQL, then stop their recorded process trees while preserving data.

The generator tests cover due-run persistence across sessions, two concurrent workers, capacity reopening after expiry, role checks, schedule validation, non-overlapping pop-up shows, optional manual expiry, retained booking history and expiry after rescheduling. Hosted jobs remained skipped by default; Docker execution remains unverified for the reason above.

Follow-up transfer verification: Python's base runtime, Node and pnpm were copied into the E-drive project and the launcher was changed to use them directly. All 35 backend tests, six frontend tests, the production build and HTTP smoke test passed with those local runtimes. The original chat outputs and scratch files were moved into the ignored `.transfer-backup/` directory.

## Permanent cancellation and notification update

47 backend tests passed against the E-drive PostgreSQL test database; six frontend tests and the TypeScript/Vite production build passed. The new notification migration passed upgrade, downgrade/reapply and drift checks. The updated HTTP smoke test confirmed that customer cancellation releases seats and the removed booking returns 404.

Twelve deletion/notification tests cover complete graph removal, customer deduplication, ownership and read acknowledgement, last-show expiry, two cleanup workers, concurrent checkout/cancellation, transaction rollback after failure, permissions/CSRF, legacy cleanup after resale, isolation from other events and expiry during a seat-lock wait or before checkout. Existing cancellation/generator tests now assert permanent removal.

Live browser verification created a temporary event and customer booking, inspected the admin confirmation panel, removed only that temporary event through the API and observed the customer's inbox update automatically. The notice showed the requested contact-admin message and apology. Mark-as-read changed the unread count from one to zero while retaining the notice. A screenshot is saved as `docs/screenshots/customer-cancellation-notice.jpg`.

The development database migration and one maintenance pass were applied; expired events and legacy cancelled records were removed under the new policy. The updated application was restarted and left running. Hosted CI stays gated off; no paid service was introduced.

## Administrator booking notification follow-up

The reported cancellation was already stored in the admin buyer's inbox. The dashboard now refreshes that inbox immediately after event deletion and shows the full newest unread message in a dismissible alert. A newer read notice no longer obscures an older unread notice. Recipients still come from bookings and active holds, regardless of account role.

50 backend tests passed, including three regressions for admin self-deletion, deletion by another admin and unread-only ordering. Six frontend tests and the TypeScript/Vite production build passed. No schema change was needed. The running admin dashboard was checked visually with its existing unread cancellation; the contact-admin message and apology were visible. Screenshot: `docs/screenshots/admin-customer-notice.jpg`.

The project and updated guides remain together on E:. The application was left running, and hosted CI remains gated off.

## Delete confirmation navigation

The event trash button now scrolls the confirmation panel to the top of the viewport and focuses it for keyboard and screen-reader users. Repeating the click for the same event returns to the existing prompt. Reduced-motion preferences disable the scroll animation.

TypeScript and the Vite production build passed. Browser checks from the bottom of the event list verified both the initial click and a repeated click: the confirmation held focus and settled about 20px below the viewport top. The check was cancelled with Keep event. Screenshot: `docs/screenshots/delete-prompt-focus.jpg`.
