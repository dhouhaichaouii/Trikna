# Hardware integration release inventory

## Created files

- `gateway/config.py`, `gateway/main.py`, `gateway/requirements.txt`, `gateway/.env.example`, `gateway/README.md`, `gateway/tests/test_gateway.py`
- `docker-compose.hardware.yml`, `.env.hardware.example`
- `backend/tests/__init__.py`, `backend/tests/test_hardware.py`, `frontend/e2e/hardware.spec.ts`
- `docs/hardware-startup.md`, `docs/hardware-validation.md`, `docs/hardware-release.md`

## Updated files

- API and hardware behavior: `backend/app/api.py`, `config.py`, `main.py`, `monitoring.py`, `prediction.py`, `provision.py`, `routes.py`, `schema.py` in `backend/app/`
- Interface: `components.tsx`, `expert.tsx`, `operations.tsx`, `public.tsx`, `types.ts` in `frontend/src/`
- Deployment and docs: `docker-compose.yml`, `.dockerignore`, `.gitignore`, `README.md`, `docs/hardware-integration.md`, `docs/ai-integration.md`

The optional telemetry and station settings extensions use existing JSON columns. The current migration still applies. Simulation remains a separate deployment with existing demo data and providers.

## Software validation

- Python suite: 13 passed. Covers source isolation, optional fields, invalid ultrasonic data, duplicate IDs, delayed observations, critical alert persistence through fault and staleness, communication recovery, WebSocket telemetry event, CSV expansion, feature time-grid and classifier compatibility, timestamp reconstruction and outbox retry.
- Vite production build: passed. Existing bundle-size advisory remains.
- Playwright: 1 hardware test and 2 simulation regressions passed against isolated Compose projects. The hardware test used a labeled software fixture in a separate database and checked the live browser update, ultrasonic distance, red LED command, absence of Simulation Lab and routing unavailable state. No fixture observation was inserted into a production hardware database.
- Deployment smoke: PostgreSQL, API and frontend started in hardware mode, and a provisioned laboratory station initially had no coordinates or telemetry.

Device programming and bench verification are handled by the IoT team. See [startup](hardware-startup.md), the [IoT communication contract](hardware-integration.md), [integration acceptance](hardware-validation.md) and [model integration](ai-integration.md).
