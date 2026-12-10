# TRIKNA

![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)

![PostgreSQL](https://img.shields.io/badge/database-PostgreSQL%2017-336791)

![React](https://img.shields.io/badge/frontend-React%2019-087ea4)

![XGBoost](https://img.shields.io/badge/ML-XGBoost-006C5B)

![Docker Compose](https://img.shields.io/badge/deployment-Docker%20Compose-2496ed)

## Project overview

TRIKNA is an IoT and AI-based flood-monitoring and early-warning prototype for vulnerable road crossings in Tunisia. It combines local water-level sensing, autonomous warnings, backup LoRa communication and Expert/Citizen dashboards.

Developed by **QUEENS TEAM** for the **TSYP14 Technical Challenge**.

## Live Demo — Try TRIKNA Online

The public Render URL is pending deployment. Once verified, this section will link directly to the Citizen homepage and the Expert dashboard.
https://trikna-public-demo.onrender.com

| Demo access | Value |
| --- | --- |
| Citizen interface | Public URL pending, path `/` |
| Expert dashboard | Public URL pending, path `/expert` |
| Shared Expert login | `jury-demo` / `Try-Trikna-2026` |

The public account is for a shared simulation database. **TRIKNA-001** shows the real XGBoost classifier on simulated measurements. Other stations can show the existing synthetic or baseline forecasts. Use sample reports and photos without personal information.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2Fdhouhaichaouii%2FTrikna)

Follow the [Render deployment and verification guide](docs/render-deployment.md).

## Quick Start — Run the Application

### 1. Prerequisites

Install Git and Docker Desktop with Linux containers enabled. Use Docker Compose **2.24.4 or later** for the hardware override. Use PowerShell for the commands below. Node.js 24 and npm are useful for local frontend tests, and Python 3.12 for local backend tests. Docker builds supply both runtimes when running the application.

### 2. Clone the repository

```powershell
git clone https://github.com/dhouhaichaouii/Trikna.git
Set-Location Trikna
docker version
docker compose version
```

### 3. Choose an operating mode

| Mode | When to use it |
| --- | --- |
| Simulation | Explore the application without ESP32 hardware. |
| Hardware | Connect the real station and use the pretrained XGBoost classifier. |

Pick one operating mode below. Compose creates PostgreSQL and its named volume on the first start. The API container runs `alembic upgrade head` before starting FastAPI. The API creates the configured operator on startup. Simulation stations are seeded automatically, and the hardware station is provisioned explicitly.

### Option A — Simulation mode

Run the application without physical equipment. The simulator uploads labeled synthetic telemetry and supplies scenarios for the Expert Simulation Lab. Its forecast providers are for demonstrations. The pretrained hardware classifier is used in Hardware mode.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d --wait
docker compose ps
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health'
Start-Process 'http://127.0.0.1:8080/expert'
```

Expect `source=SIMULATED` and `simulation_enabled=True`. Use the local demo login configured in [`.env.example`](.env.example). Open **Simulation Lab**, select a water-level or communication scenario, and start it. The Citizen section labels simulated stations. If the PostgreSQL password changes, update `COMPOSE_DATABASE_URL` to match. The Compose URL is distinct from the local Python `DATABASE_URL`.

Stop the simulation before reusing ports 8000 and 8080 for Hardware mode. `docker compose down` retains the named volume.

### Option B — Hardware mode

Create the local environment file from the template. This bootstrap generates URL-safe credentials only when `.env.hardware` does not exist. Keep the file private.

```powershell
if (!(Test-Path .env.hardware)) {
    $dbPassword = [guid]::NewGuid().ToString('N')
    $jwtSecret = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    $expertPassword = [guid]::NewGuid().ToString('N')
    $deviceKey = [guid]::NewGuid().ToString('N')
    $settings = Get-Content .env.hardware.example -Raw
    $settings = $settings -replace '(?m)^HARDWARE_DB_PASSWORD=\r?$', "HARDWARE_DB_PASSWORD=$dbPassword"
    $settings = $settings -replace '(?m)^HARDWARE_DATABASE_URL=\r?$', "HARDWARE_DATABASE_URL=postgresql+psycopg://trikna:${dbPassword}@db:5432/trikna_hardware"
    $settings = $settings -replace '(?m)^HARDWARE_JWT_SECRET=\r?$', "HARDWARE_JWT_SECRET=$jwtSecret"
    $settings = $settings -replace '(?m)^HARDWARE_EXPERT_PASSWORD=\r?$', "HARDWARE_EXPERT_PASSWORD=$expertPassword"
    $settings = $settings -replace '(?m)^HARDWARE_DEVICE_KEY=\r?$', "HARDWARE_DEVICE_KEY=$deviceKey"
    [IO.File]::WriteAllText((Join-Path (Get-Location).Path '.env.hardware'), $settings)
}
```

| Setting | Purpose |
| --- | --- |
| `HARDWARE_DB_PASSWORD`, `HARDWARE_DATABASE_URL` | The password and internal connection URL for the hardware PostgreSQL database |
| `HARDWARE_JWT_SECRET` | Operator-token signing secret of at least 32 characters |
| `HARDWARE_EXPERT_USER`, `HARDWARE_EXPERT_PASSWORD` | Expert login, with `expert` as the default user name |
| `HARDWARE_DEVICE_KEY` | Shared IoT credential assigned to the configured logical station |
| `HARDWARE_STATION_ID`, `HARDWARE_STATION_NAME` | Defaults to `TRIKNA-LAB` and `Station A` |
| `HARDWARE_REFERENCE_DISTANCE_CM`, `HARDWARE_SAMPLING_SECONDS` | Laboratory reference of 12 cm and one-second acquisition |
| `HARDWARE_WARNING_CM`, `HARDWARE_CRITICAL_CM` | Dashboard thresholds of 4 cm and 5 cm |
| `HARDWARE_PUBLIC_LAB_ENABLED` | Set to `true` for a Citizen demonstration. Defaults to `false` and retains laboratory status. |
| `TRIKNA_API_PORT`, `TRIKNA_FRONTEND_PORT` | Host ports, defaulting to 8000 and 8080 |
| `ACTUATOR_COMMAND_VALIDITY_MS` | AI command validity from acquisition, defaulting to 5,000 ms |

For the Citizen demonstration, set `HARDWARE_PUBLIC_LAB_ENABLED=true` in your local `.env.hardware` before starting. Keep it disabled unless laboratory visibility is intended.

Use a separate Compose project to keep hardware and simulation data isolated.

```powershell
$hardware = @('--env-file','.env.hardware','-p','trikna-hardware','-f','docker-compose.yml','-f','docker-compose.hardware.yml')
docker compose @hardware up --build -d --wait
docker compose @hardware exec -T api python -m backend.app.provision
docker compose @hardware ps
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/time'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/public/stations'
Start-Process 'http://127.0.0.1:8080/expert'
```

Expect `source=HARDWARE` and `simulation_enabled=False`. Sign in using the operator configured in the local hardware file. If public visibility is enabled, the Citizen homepage can list Station A before the first acquisition and marks its measurements unavailable. After sending a real measurement, check **Live Monitoring** and the **History** page. This read-only query independently verifies persisted acquisitions.

```powershell
docker compose @hardware exec -T db psql -U trikna -d trikna_hardware -c "SELECT message_id, timestamp, payload->>'water_level_cm' AS level_cm FROM telemetry WHERE station_id='TRIKNA-LAB' ORDER BY timestamp DESC LIMIT 5;"
```

Use the PC's LAN IPv4 address with the ESP32. The frontend binds to localhost by default, the hardware API listens on the LAN, and PostgreSQL stays on the Compose network. The [hardware setup guide](docs/embedded-setup.md) covers addressing and the Windows firewall.

### 4. Open the application

| Interface | Default URL on the Docker PC |
| --- | --- |
| Citizen | http://localhost:8080/ |
| Citizen hazard report | http://localhost:8080/report |
| Expert | http://localhost:8080/expert |
| AI predictions (Expert) | http://localhost:8080/expert/predictions |
| Health | http://localhost:8000/api/v1/health |
| Swagger UI | http://localhost:8000/docs |
| OpenAPI specification | http://localhost:8000/openapi.json |

For Expert login, use the credentials from your local `.env` (Simulation) or `.env.hardware` (Hardware). Do not commit these files.

### 5. Verify the application

Use the health checks and `docker compose ps` commands above. In Hardware mode, verify actual incoming acquisitions in Live Monitoring and check the API logs if no measurements arrive.

### 6. Stop or restart

Simulation:

```powershell
docker compose down
docker compose up -d --wait
```

Hardware (define `$hardware` as shown in Option B, in the same PowerShell session):

```powershell
docker compose @hardware down
docker compose @hardware up -d --wait
```

Do not use `down -v` unless you intentionally want to delete the persistent database volume. Stop the other mode before starting a stack that uses the same host ports.

## Contents

- [Quick Start — Run the Application](#quick-start--run-the-application)
- [Application features](#application-features)
- [System architecture](#system-architecture)
- [Technology stack](#technology-stack)
- [Repository structure](#repository-structure)
- [IoT and hardware setup](#iot-and-hardware-setup)
- [Artificial intelligence pipeline](#artificial-intelligence-pipeline)
- [API documentation](#api-documentation)
- [Testing and validation](#testing-and-validation)
- [Troubleshooting](#troubleshooting)
- [Sustainable development goals](#sustainable-development-goals)
- [Limitations and future improvements](#limitations-and-future-improvements)
- [Team](#team)

## Application features

| Interface | Capabilities |
| --- | --- |
| Expert | Overview with water-level chart, live raw and filtered levels, filtered rate of change, communication path, AI prediction score and score history, device and restart monitoring, alert acknowledgement, filtered history, CSV export, reports and citizen-report review |
| Citizen | Published stations with current water level, observed and anticipated risk, confirmed anticipatory alerts, last update and availability. Hazard reports accept a category, location, description and optional photo. |

The interface is available in **English, French and Arabic**, with right-to-left layout for Arabic. The Simulation Lab is available in Simulation mode.

## System architecture

```mermaid
flowchart LR
    sensor["HC-SR04 ultrasonic sensor"] --> a["ESP32 Station A"]
    a -->|"Autonomous local alarm at 5 cm"| actuators["Red LED and buzzer"]
    a -->|"Primary: Wi-Fi + HTTP"| api["FastAPI"]
    a -.->|"Backup uplink: LoRa"| b["ESP32 Station B relay"]
    b -->|"Wi-Fi + HTTP, same station ID"| api
    api -->|"Store raw acquisitions"| pg[("PostgreSQL")]
    pg --> prep["Causal preprocessing"]
    prep --> fe["Feature engineering: 18 hydraulic + 4 weather"]
    fe --> model["XGBoost: 30 s crossing score"]
    model --> risk["Risk tiers + 3 consecutive confirmations"]
    risk -->|"Persist predictions and alerts"| pg
    api --> expert["Expert dashboard"]
    api --> citizen["Citizen interface"]
    api -.->|"Direct Wi-Fi AI command; physical execution to validate"| a
```

- **Primary uplink.** Station A timestamps the original acquisition and sends it over Wi-Fi using `X-Device-Key`. The backend stores raw telemetry and derives monitoring values.
- **Backup uplink.** Station B is a relay for the same logical station. The API accepts `LORA_RELAY` and deduplicates by station, source, and message ID. A-to-B radio failover and return to Wi-Fi require a compatible firmware pair and physical validation.
- **Downlink and alarms.** The backend supports time-limited AI commands in telemetry responses. The current prototype plans AI actuator control through direct Wi-Fi to A only; physical execution remains to be validated. B is an uplink-only relay, with no LoRa downlink to A. The local threshold drives the LED and buzzer independently of the backend. The intended firmware combines local and AI contributions with a logical OR.
- **Presentation.** Expert endpoints use JWT bearer authentication. The Citizen interface consumes a limited public projection and submits hazard reports. REST and WebSocket refreshes keep the dashboards current.

## Technology stack

| Layer | Technologies |
| --- | --- |
| IoT and embedded systems | ESP32, Arduino IDE, HC-SR04, SX1278, red LED, and buzzer |
| Wireless communication | Local Wi-Fi and HTTP for uplink, LoRa point-to-point relay design |
| Backend and REST API | Python 3.12, FastAPI, Pydantic, Uvicorn, JWT, WebSocket |
| Database | PostgreSQL 17 in Compose, SQLAlchemy and Alembic, SQLite for local development and backend tests |
| Data processing | SWMM/PySWMM for offline synthetic scenarios, pandas and NumPy, causal processing at 1 Hz |
| Machine learning | XGBoost CPU 3.4.1, scikit-learn evaluation, native JSON inference artifact |
| Frontend | React 19, TypeScript, Vite, TanStack Query, React Router, Recharts, Tailwind CSS |
| Containerization and deployment | Docker Compose v2, Nginx reverse proxy |
| Testing | pytest, FastAPI TestClient, Playwright, TypeScript type checking and Vite builds |

## Repository structure

```text
TRIKNA/
├── backend/
│   ├── app/                 API, persistence, monitoring, preprocessing and prediction
│   ├── migrations/          Alembic schema revisions
│   └── tests/               API, data processing and inference regression tests
├── frontend/
│   ├── src/                 Expert and Citizen interfaces
│   ├── public/              Static application icon
│   ├── e2e/                 Playwright scenarios
│   ├── Dockerfile           Frontend build and Nginx image
│   └── nginx.conf           API and WebSocket proxy
├── models/                  Trained XGBoost JSON, metadata and reference joblib
├── ai/artifacts/            Optional legacy forecast adapter documentation
├── simulator/               Virtual station scenarios, telemetry and CSV replay
├── gateway/                 Optional standalone Python gateway and tests
├── data/demo/               Small synthetic CSV fixture
├── docs/                    Deployment, API, hardware and validation guides
├── docker-compose.yml       Simulation stack and shared services
├── docker-compose.hardware.yml
├── Dockerfile.backend
├── .env.example
└── .env.hardware.example
```

Station A and Station B Arduino sketches are maintained separately by the IoT team. Obtain the matching firmware pair from that team. The standalone Python gateway is separate from the ESP32-to-ESP32 relay path.

## IoT and hardware setup

Station A uses an ESP32, HC-SR04, red LED, buzzer and an SX1278 module for the relay path. Station B uses an ESP32 and an SX1278 receiver. The laboratory profile uses a 12 cm reference, a 10 cm measurable water range and a 16.9 cm tank height. Validate the physical reference on the bench and record any calibration changes in both the station configuration and firmware.

Follow the [wiring, Arduino IDE and bench-test guide](docs/embedded-setup.md) and the [IoT contract](docs/hardware-integration.md). The [physical acceptance checklist](docs/hardware-validation.md) covers direct Wi-Fi, relay telemetry, disconnection, deduplication and sensor faults. The [actuator command contract](docs/actuator-command-contract.md) covers expiry and the remaining firmware work for AI actuation.

## Artificial intelligence pipeline

1. **Synthetic data.** Offline training scripts used SWMM hydraulic models through PySWMM to generate scenarios. Sensor noise and missing observations were simulated before filtering and feature engineering. The full generator, training dataset and notebook are maintained separately. [`data/demo/sample.csv`](data/demo/sample.csv) is a runtime demonstration fixture.

2. **Causal preprocessing.** The backend uses a one-second acquisition grid, forward-fills at most two missing seconds, and uses a trailing median of three values with a minimum of one. A longer gap or a detected ESP32 boot change resets the filter. Raw measurements remain stored in PostgreSQL.

3. **Feature engineering.** The 18 hydraulic features include level, five lagged levels and their rise rates in cm/s, three rolling means and population standard deviations, and five-second acceleration. Four weather features encode forecast rainfall means over 10, 20 and 30 seconds and the maximum over 30 seconds. The vector requires 21 consecutive finite filtered levels and all required inputs, in the [metadata order](models/xgb_flood_30s_meta.json).

4. **Training and inference.** `C_22_masquage_pluie` uses weather masking during training, replacing the four rainfall inputs with missing values for 25% of scenarios. Development and test samples are separated by scenario. The binary target is a crossing of **5 cm** in the next **30 seconds**, given a level below 5 cm at acquisition. Hardware Compose mounts the pretrained [native model](models/xgb_flood_30s.json) and metadata read-only. The API validates and loads them at startup. The background worker applies the existing preprocessing and classifier to recent acquisitions as they become available. It suspends inference if the current raw or filtered level has already reached 5 cm. The reference joblib supports parity checks. The native model is sufficient at runtime and requires no retraining.

5. **Demo weather and confirmation.** All four weather inputs use the fixed **40 mm/h** assumption tagged `FIXED_DEMO_ASSUMPTION`. Three successive acquisition seconds with scores at or above the classification threshold confirm an anticipatory alert. A lower score, invalid prediction, acquisition gap or reboot resets confirmation. The observed alert remains a separate threshold-based decision.

| Score | Anticipated risk |
| --- | --- |
| Below 0.30 | Normal |
| 0.30 to just below the model threshold | Moderate |
| Model threshold to just below 0.80 | High |
| 0.80 through 1.00 | Critical |
| Unavailable | Unknown |

The artifact threshold is `0.5900000000000001`, displayed as **59%**. The 30% and 80% boundaries are operational display tiers.

### Held-out synthetic test results

| Notebook condition | PR-AUC (average precision) | ROC-AUC | Recall | Precision | F2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `pluie_presente` — rainfall features supplied | 0.875 | 0.983 | 0.909 | 0.640 | 0.838 |
| `pluie_absente` — rainfall features masked | 0.700 | 0.916 | 0.764 | 0.486 | 0.685 |

Source: the saved final-test output of the separately supplied `flood_model_colab.ipynb`, section **7. Final models and final test**, rows for `C_22_masquage_pluie`. These are per-sample synthetic results at the classification threshold. They measure the classifier before the three-confirmation policy and do not establish physical warning performance or probability calibration.

## API documentation

Open [Swagger UI](http://localhost:8000/docs) on the Docker PC. REST paths are prefixed with `/api/v1`.

| Access | Method and path | Purpose |
| --- | --- | --- |
| Public | `GET /health`, `GET /time` | Database-backed health and local UTC clock in milliseconds |
| Device key | `POST /telemetry`, `POST /telemetry/batch` | Ingest one or more acquisitions |
| Public | `GET /public/stations` | Limited public station, level, risk and alert projection |
| Public | `POST /citizen-reports` | Submit a citizen report using multipart form data |
| Operator login | `POST /auth/login` | Exchange configured credentials for a JWT |
| Expert JWT | `GET /dashboard/overview`, `GET /stations/{id}/latest`, `GET /stations/{id}/health`, `GET /stations/{id}/history` | Monitoring, device status and telemetry history |
| Expert JWT | `GET /stations/{id}/predictions`, `GET /stations/{id}/predictions/history` | Current forecast and stored score history |
| Expert JWT | `GET /alerts`, `POST /alerts/{id}/acknowledge` | Alerts and acknowledgement |
| Expert JWT | `GET /citizen-reports`, `PATCH /citizen-reports/{id}/status` | Review citizen reports |
| Expert JWT | `GET /reports/summary`, `GET /reports/export` | Station summaries and exports |

Use `Authorization: Bearer <JWT>` for Expert REST requests. For the Expert WebSocket at `/ws/monitoring`, send `{"token":"<JWT>"}` as the first frame. Public notifications use `/ws/monitoring?scope=public`. The full field list and response details are in the [API contract](docs/api-contract.md).

Example single-device request body, for use only with an **isolated test deployment**. Send it to `POST /api/v1/telemetry` with `Content-Type: application/json` and `X-Device-Key: <configured device key>`. Replace the example timestamp with the actual acquisition time in UTC and use a unique message ID.

```json
{
  "station_id": "TRIKNA-LAB",
  "source": "HARDWARE",
  "message_id": "station-a-boot-example-42",
  "timestamp": "2026-12-10T12:00:00.000Z",
  "timestamp_origin": "DEVICE_UTC",
  "communication_mode": "WIFI_DIRECT",
  "water_level_cm": 3.2,
  "distance_cm": 8.8,
  "sensor_valid": true,
  "firmware_version": "example-esp32-build"
}
```

The response reports `message_id`, `duplicate` and `live`. A single hardware submission can also carry an optional, expiring `actuator_command`. Forwarded messages preserve the original ID and acquisition time. See [Pydantic schema](backend/app/schema.py), [IoT contract](docs/hardware-integration.md) and [actuator command contract](docs/actuator-command-contract.md).

## Testing and validation

Use the [reproducible validation guide](docs/verification.md) for backend tests, TypeScript and Vite builds, isolated Playwright runs in both modes, classifier parity and missing-artifact scenarios. The [hardware acceptance checklist](docs/hardware-validation.md) is for physical verification and is separate from software tests.

Latest verified software run, December 10, 2026: **35 backend tests passed**, the **TypeScript/Vite build passed**, and **6 Playwright scenarios passed** across four isolated Compose configurations.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Docker fails to start | Start Docker Desktop, confirm Linux containers, then run `docker compose version` and `docker compose @hardware ps`. Inspect `docker compose @hardware logs db api`. If ports are occupied, stop the other stack or configure distinct host ports. |
| Backend is unreachable | Check `/api/v1/health` on the PC, then from a device on the ESP32 network. Check the hardware override, the API port, the Windows Private firewall rule and Wi-Fi client isolation. |
| ESP32 sends no measurements | Check the configured server base URL, station ID, key, clock and serial HTTP status. An empty ingestion log suggests the request did not reach this API instance. HTTP 401 points to authentication and 422 to schema validation. |
| Server IP changed | Read the current Wi-Fi adapter IPv4 address. Update both devices' saved backend address and confirm `/health` and `/time` on the new address. |
| Station is disconnected | Verify acquisition timestamps and arrival frequency. `TRIKNA-LAB` becomes stale at 10 seconds without a fresh acquisition. A sensor fault can occur while communication still works. |
| AI prediction is unavailable | Check model availability and the read-only `models/` mount, sensor state, 21 consecutive filtered values and the model's below-5-cm input domain. |
| TRIKNA-LAB is absent from Citizen | Provision it in Hardware mode, set `HARDWARE_PUBLIC_LAB_ENABLED=true` privately and recreate the API with the hardware overlay. Verify `GET /api/v1/public/stations`. |
| LoRa relay is unavailable | Compare transmitter and receiver settings and frame versions. Verify antennas, power, B's radio reception and B's Wi-Fi POST. Inspect `LORA_RELAY` in Expert after a fresh packet. Relay acceptance in the backend establishes software compatibility only. |
| PostgreSQL connection fails | Verify database name, URL password encoding and that the host inside Compose is `db`. Changing the Compose password variable does not rotate an existing PostgreSQL role password in a persisted volume. Preserve the existing volume and reconcile the credentials. |

## Sustainable development goals

| Goal | Project contribution |
| --- | --- |
| SDG 9 · Industry, Innovation and Infrastructure | Demonstrates low-cost sensing, resilient communication and software for monitoring vulnerable crossings. |
| SDG 11 · Sustainable Cities and Communities | Helps make local hazard information visible and gives citizens a channel to report dangerous conditions. |
| SDG 13 · Climate Action | Supports adaptation and preparedness through monitoring and early warning for flood-related hazards. |

These are intended contributions of the design. The prototype has yet to measure community-scale outcomes.

## Limitations and future improvements

- The laboratory profile has one logical monitoring station, a limited measurement range and synthetic training evidence. Field calibration, independent field evaluation and weather-input validation are needed before operational use.
- The demo uses assumed rainfall rather than a weather feed. A future deployment could validate forecast inputs and measure warning performance under real conditions.
- Physical failover, return to Wi-Fi, and direct Wi-Fi AI command execution need bench validation with the final firmware pair. HTTP on the laboratory LAN is intended for a trusted network.
- Station B can evolve into an independent monitoring station with its own sensor, identity and telemetry stream while retaining its backup relay role for Station A.

## Team

| | |
| --- | --- |
| Project | **TRIKNA** |
| Team | **QUEENS TEAM** |
| Event | **TSYP14 Technical Challenge** |
