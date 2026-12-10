# API contract

OpenAPI is served at http://localhost:8000/openapi.json and Swagger at http://localhost:8000/docs. REST paths start with `/api/v1`. UTC timestamps include an offset. Validation errors use the FastAPI detail array. Domain and authentication errors return a detail string with the corresponding HTTP status.

| Area | Access | Calls |
| --- | --- | --- |
| Auth | Login public, profile bearer | POST auth/login, GET auth/me |
| Monitoring | Expert bearer | GET dashboard/overview, stations, stations/{id}, stations/{id}/latest, stations/{id}/health |
| Ingestion | X-Device-Key | POST telemetry, telemetry/batch |
| Predictions | Expert bearer | GET stations/{id}/predictions, POST stations/{id}/predictions/run |
| Alerts | Expert bearer | GET alerts, alerts/{id}, POST alerts/{id}/acknowledge |
| Citizen reports | Submission public, review expert | POST citizen-reports, GET citizen-reports, GET citizen-reports/{id}/photo, PATCH citizen-reports/{id}/status |
| Citizen map and routes | Public | GET public/stations, GET routes/options, POST routes/check |
| History | Expert bearer | GET stations/{id}/telemetry, stations/{id}/history |
| Reports | Expert bearer | GET reports/summary, reports/export |
| Configuration | Expert bearer | PATCH stations/{id}/settings |
| Simulation | Expert bearer | GET simulation/scenarios, simulation/status and POST simulation/start, pause, stop, reset, scenario, controls |
| Worker | Simulator credential | GET and POST simulation/worker |
| System | Public | GET health, time |

Open `/ws/monitoring` and send `{"token":"JWT"}` as the first frame for expert access. Open `/ws/monitoring?scope=public` for station invalidations. Events use `{"type":"telemetry.updated","data":{...}}`. The server emits application heartbeats during idle periods. Fetch a REST snapshot on each connection, including reconnects.

The [IoT communication contract](hardware-integration.md) covers local clock synchronization, authenticated ingestion and communication states for `TRIKNA-LAB`.

Routes connect Tunis with Nabeul, Jendouba or Kairouan. They provide demo geometries and the condition of matched crossings at the time of the check. A route with incomplete coverage can contain hazards anywhere along its geometry.
