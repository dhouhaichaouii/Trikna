# Verification results

Executed on December 9, 2026.

| Check | Result |
| --- | --- |
| Python unit and integration suite | 7 passed |
| Playwright on headless Edge against the Compose frontend and PostgreSQL-backed API | 2 passed |
| TypeScript and Vite production build | Passed |
| Docker Compose build and startup | PostgreSQL, API, frontend and simulator running. Alembic revision 0001 applied. |
| Live simulator validation | Local warning continued through simulated LoRa loss. Monitoring became stale and UNKNOWN. Recovery uploaded two queued observations with original measurement timestamps and later reception timestamps. Backup power and low battery were visible. |
| CSV replay and persistence | The standalone replay committed three sample rows through the live API. PostgreSQL contained all three before and after an API restart. |
| Visual inspection | Compared the three original-resolution Appendix A references against desktop captures and checked the Arabic report page at 390 px. Browser tests exercised the schematic map fallback. |

Backend tests cover API authentication, per-station ingestion credentials, source isolation, idempotent telemetry, out-of-order history, KPI calculation, alert acknowledgement, stale and invalid observations, local edge hysteresis, buffer recovery, provider switching, missing real-model artifacts, uploads, citizen report review, the public stations API, CSV and restart persistence.

The browser tests cover the public flood map and report submission, desktop and narrow RTL rendering, expert login and navigation, forecast generation, Simulation Lab, and an expert KPI update triggered by WebSocket telemetry without a reload.

## MVP cleanup validation

| Check | Result |
| --- | --- |
| Backend in an isolated Docker container | 30 passed. The retired itinerary endpoints return HTTP 404 in both modes. |
| TypeScript and Vite production build | Passed. Vite reported a bundle chunk above its advisory limit. |
| Playwright with Chrome and disposable PostgreSQL databases | 5 passed across four stacks: public and expert simulation views, hardware monitoring, the real classifier and the unavailable classifier. The two classifier tests were each skipped in the complementary stack. |

Physical Wi-Fi and LoRa failover, sensor calibration and actuator checks remain part of the [two-ESP32 validation](hardware-validation.md).

The test runner emitted a Starlette TestClient deprecation warning about its HTTPX integration. Vite emitted a 500 kB advisory for the main bundle, which built successfully at about 512 kB uncompressed. Browser assertions used the offline map to keep them independent of tile service availability. Physical ESP32 sensors, the LoRa radio, hardware calibration, field thresholds and a trained model require separate validation.
