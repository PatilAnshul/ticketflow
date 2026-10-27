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
