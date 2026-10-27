# TicketFlow

A seat-booking app built with React, FastAPI and PostgreSQL. Browse events, choose seats, reserve them for five minutes and complete a simulated checkout. Administrators manage the catalogue and see occupancy and simulated revenue.

The main engineering problem is seat ownership. A page can show a seat as available while someone else is choosing it. TicketFlow resolves that at reservation time with PostgreSQL row locks, then keeps checkout retries from creating duplicate payments or bookings.

## Run with Docker

Install Docker with Compose, then run these commands from the repository root:

```sh
cp .env.example .env
docker compose up --build -d
docker compose exec api python -m app.db.seed --demo
```

In PowerShell, use `Copy-Item .env.example .env` for the first command.

- App: [localhost:8080](http://localhost:8080)
- Interactive API docs: [localhost:8000/docs](http://localhost:8000/docs)
- OpenAPI schema: [localhost:8000/openapi.json](http://localhost:8000/openapi.json)

The migration service finishes before the API and cleanup process start. The database uses a named volume; `docker compose down` stops the application while keeping its data.

The optional seed adds six curated events, three venues, two accounts and an example booking, then enables the local random-event schedule and adds its first pop-up. It skips if the demo admin already exists, preserving your changes. Both demo accounts use `TicketFlow-demo-2026`:

| Account | Email |
| --- | --- |
| Customer | `demo@ticketflow.dev` |
| Administrator | `admin@ticketflow.dev` |

These credentials are for local demonstrations. For your own administrator, run:

```sh
docker compose exec api python -m app.jobs.create_admin --email you@example.com --name "Your name"
```

The command prompts for a password. Public registration always creates a customer.

## Work on the code

Use Python 3.12+, Node 22+, pnpm 11.25.0 and PostgreSQL 17+. Copy `.env.example` to `.env`, create the `ticketflow` database and adjust `DATABASE_URL` for your local server.

```sh
cd backend
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install -e . --no-deps
python -m alembic upgrade head
python -m app.db.seed --demo
python -m uvicorn app.main:app --reload
```

In another terminal:

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Vite serves the client on port 5173 and proxies `/api` to port 8000. Run `python -m app.jobs.maintenance` in a third backend terminal for cleanup and scheduled random events, or add `--once` for a single pass. Hold and listing expiration remain correct even while this process is stopped.

## Create events and keep discovery fresh

Sign in as an administrator and choose **Dashboard → Create event**. Add its details and an optional listing expiry date, then schedule a show with a venue and prices under **Shows**.

**Dashboard → Generator** can add a random event immediately or turn automatic additions on/off. Set the interval, minimum lead time before a show and the maximum live generated events. Each pop-up gets a show, 40 seats, section prices and an expiry matching the show's end. Shared pop-up venues are scheduled without overlaps. Discovery refreshes every 15 seconds.

The schedule is stored in PostgreSQL, so a restart preserves it. Maintenance checks every 10 seconds and creates at most one event per due pass, without a burst of missed events after downtime. When the live-event limit is reached, it waits for capacity. Expired listings leave discovery immediately by database-time filtering; housekeeping archives them later. Bookings, payments and seat history remain available.

New installations keep automatic generation off until enabled; the optional demo seed enables it. The generator uses local templates and randomness, with no AI or external API.

## Checks

The backend suite uses a disposable PostgreSQL database, including the contention tests. It refuses a test database whose name does not end in `_test`, and clears its tables between tests.

```sh
docker compose --profile test run --build --rm test
```

Or create `ticketflow_test` locally, set `TEST_DATABASE_URL` to its asyncpg URL and run `python -m pytest -q` from `backend/`. In PowerShell:

```powershell
$env:TEST_DATABASE_URL='postgresql+asyncpg://ticketflow:ticketflow_local@localhost:5432/ticketflow_test'
python -m pytest -q
```

From `frontend/`, run `pnpm test` and `pnpm build`. The seeded HTTP smoke test is `python scripts/smoke.py` from the repository root, with the backend virtual environment active. It checks port 8080; pass `--base-url http://localhost:8000` to exercise the API directly.

GitHub Actions is configured for the PostgreSQL suite, migration drift, frontend checks and a full Compose HTTP smoke test. Hosted jobs are opt-in: set repository variable `ENABLE_HOSTED_CI=true` only after checking the account's free allowance and a spending budget that blocks paid overages. The default skips hosted jobs and uses no runner minutes. All commands also run locally. See [the verification record](docs/verification.md) for checks actually run and their limits.

## Rules that affect the UI

- A hold contains at most eight seats and succeeds for all of them or none.
- Holds last five minutes by default, bounded by the show's start. Expired holds stop blocking seats immediately.
- A failed simulated payment is recorded and leaves the hold active until expiry. Retrying that attempt uses its original key; another payment attempt uses a new key.
- Cancel at least two hours before the show for a full simulated refund. Cancellation releases every seat in the booking. Repeated cancellation returns the same cancelled booking.
- A venue represents one auditorium. Scheduling rejects overlaps. Layouts are fixed once shows exist; show dates and prices are fixed after the first reservation. Event duration is fixed once shows exist.
- Hiding an event removes it from discovery and blocks new holds. Existing show links and bookings remain readable.
- Money is integer paise in the API and database. The UI displays rupees. Timestamps are UTC; the UI displays local time. Discovery's date filter uses UTC calendar dates.

## Find your way around

```text
backend/app/api/           HTTP routes and dependencies
backend/app/core/          Settings, sessions, permissions, errors
backend/app/models/        Tables and database constraints
backend/app/schemas/       Validated request and response types
backend/app/services/      Transactions and business workflows
backend/app/repositories/  Queries and aggregate reports
backend/app/jobs/          Cleanup and administrator creation
backend/alembic/           Versioned schema changes
backend/tests/             PostgreSQL-backed API and concurrency tests
frontend/src/pages/        Customer and administrator screens
frontend/src/lib/          Typed Fetch client, account state, formatting
docs/                     Diagrams, decisions and test record
```

Start with [LEARNING_GUIDE.txt](LEARNING_GUIDE.txt) if you are learning the stack. [Architecture](docs/architecture.md) covers the diagrams and invariants; [design notes](docs/design.md) explain the tradeoffs.

## Prepared Windows installation

The prepared Windows copy includes Python, Node, pnpm and PostgreSQL under `.local/`, plus the backend environment and frontend dependencies. Start it with `scripts/start-local.ps1`; stop it with `scripts/stop-local.ps1`. Both use project-local paths. Run frontend commands with `scripts/frontend.ps1 test` or `scripts/frontend.ps1 build`. `START_HERE.txt` contains the local run guide.

The original chat workspace was moved into `.transfer-backup/` as a recovery copy. It is not used by the application. All active source, guides, screenshots, database files and tools are in this project directory. Local tools, data and the backup remain outside Git.
