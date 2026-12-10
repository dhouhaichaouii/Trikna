# TRIKNA

TRIKNA is a flood-monitoring prototype for road crossings in Tunisia. The public site supports route checks, a flood map and citizen reports. The expert workspace provides live monitoring, forecasts, alerts, device health, historical exports, reports, settings and a Simulation Lab. The demo uses six synthetic crossings and one primary virtual laboratory station. Road decisions remain with the responsible authority.

## Run with Docker

For Station A integration, follow the [Windows hardware-mode startup](docs/hardware-startup.md) and the [IoT communication contract](docs/hardware-integration.md). Hardware mode uses the Compose override and a separate PostgreSQL database. The IoT team manages device programming separately.

From this directory, with Docker Desktop or Docker Engine and Compose v2 running:

```sh
docker compose up --build
```

| Service | URL |
| --- | --- |
| Public site | http://localhost:8080 |
| Expert workspace | http://localhost:8080/expert |
| FastAPI health | http://localhost:8000/api/v1/health |
| Swagger UI | http://localhost:8000/docs |
| WebSocket | ws://localhost:8080/ws/monitoring |

Development expert credentials are **expert** / **trikna-demo**. PostgreSQL data lives in the Compose named volume. `docker compose down` stops services and preserves the volume. The API runs Alembic before accepting requests. To override the host API port, set `TRIKNA_API_PORT`. The frontend still uses the internal API service.

Copy `.env.example` to `.env` to override settings. Compose uses `COMPOSE_DATABASE_URL` rather than the local `DATABASE_URL`. If changing `POSTGRES_PASSWORD`, update the password in `COMPOSE_DATABASE_URL` to match. The default Compose addresses are bound to localhost and the embedded credentials are for local demonstration.

## Run without Docker

Use Python 3.12 and Node.js 24. From the repository root:

```powershell
# Windows PowerShell
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000
```

```sh
# Linux
cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn backend.app.main:app --port 8000
```

In a second terminal at the root, run `.venv\Scripts\python.exe -m simulator.main` on Windows or `.venv/bin/python -m simulator.main` on Linux. In a third terminal run `cd frontend`, `npm ci`, and `npm run dev`. PowerShell can use `npm.cmd` if script execution is restricted. Visit http://localhost:5173 and http://localhost:5173/expert. The API and Swagger URLs stay on port 8000.

Local development defaults to a persistent SQLite file in the project root. To run against a local PostgreSQL instance, point `DATABASE_URL` to `postgresql+psycopg://USER:PASSWORD@HOST:5432/DB` and apply the same migrations. Stop the continuously running simulator before replaying historical CSV rows. Use a separate database for clean replay demonstrations.

## Verification

```sh
python -m pytest backend/tests -q
cd frontend
npm run build
npx playwright install chromium
npm run test:e2e
```

Run browser tests against the live development stack with the demo credentials. Set `TRIKNA_E2E_URL=http://localhost:8080` for Compose and `PLAYWRIGHT_BROWSER` to use an installed compatible browser. The browser suite writes screenshots to `frontend/test-results/`.

## Project layout

```text
backend/app/           FastAPI, data models, risk, routes, predictions and simulator controls
backend/migrations/    Alembic revisions
backend/tests/         API, persistence and simulator integration tests
frontend/src/          Expert and public React interfaces
frontend/e2e/          Playwright browser tests
simulator/             Scenario engine, edge rules, gateway and CSV replay
ai/artifacts/         Site-owned model files when available
data/demo/             Synthetic data notes and CSV fixture
docs/                  Architecture, integration, demonstration and verification
```

- [Jury demonstration guide](docs/demo-guide.md)
- [Hardware integration](docs/hardware-integration.md)
- [AI integration](docs/ai-integration.md)
- [Architecture](docs/architecture.md)
- [API contract](docs/api-contract.md)
- [Test results](docs/test-results.md)
