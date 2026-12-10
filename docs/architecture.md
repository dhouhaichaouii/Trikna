# Architecture

The browser calls the versioned FastAPI API and subscribes to /ws/monitoring. PostgreSQL is the default in Compose. SQLite supports local development and integration tests. API and simulator are separate processes. The simulator exchanges commands and virtual lab state through worker endpoints and sends measurement packets through the same ingestion contract as a hardware gateway.

```mermaid
flowchart LR
    Sensors[Virtual sensors] --> Edge[Local ESP32 rules]
    Edge --> Outputs[Virtual LED and buzzer]
    Edge --> Radio[Simulated LoRa and buffer]
    Radio --> Gateway[HTTP gateway]
    Gateway --> Ingest[Authenticated telemetry API]
    Ingest --> Store[(Observations and alerts)]
    Store --> API[Monitoring and forecasting]
    API --> UI[Citizen and expert interfaces]
    Edge --> Lab[Expert Simulation Lab]
```

The write transaction locks the station before checking the message ID, saving the measurement and updating alerts. Server reception and measurement timestamps are recorded independently. Delayed packets remain queryable by measurement time. Risk and alert evaluation use fresh live readings. A stale, invalid or explicitly disconnected observation yields unknown crossing risk. Health, local warning, prediction, and road decisions have separate meanings. Alert acknowledgements record an operator, and condition recovery determines alert resolution.

The expert stream sends committed event notifications. The public stream sends station invalidations with station IDs. The browser refetches snapshots after events and reconnection. The app uses one API process for its WebSocket registry and link watchdog.

A station ID belongs to a single source. The active read mode filters station data. Credential-derived source, registered station source and packet source must agree. Synthetic seed data is generated once per missing simulated station. The local SQLite database and Compose volume retain history through restarts.

Appendix A was extracted from PDF page 28 at 1900×823, 1596×767 and 1617×712. The frontend uses cropped logos from these references, with the screenshot layouts adapted for station selection, responsive navigation, system state and keyboard interaction.
