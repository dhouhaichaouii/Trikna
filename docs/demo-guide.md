# Jury demonstration

For the physical demonstration, follow the [hardware startup guide](hardware-startup.md) and the [two-ESP32 checklist](hardware-validation.md). In Expert, show the current communication path, the raw and filtered levels, the observed alert status and the separate XGBoost score at 30 seconds. Review a citizen report, then export station history. The laboratory station is private and appears only in Expert.

## Separate simulation demonstration

1. Start the simulation stack, open the public flood map and select a simulated crossing. Show the acquisition time and observed status. Use the schematic layer to demonstrate offline viewing.
2. Submit a road or ford report. Record its identifier. Open Espace expert and sign in as `expert` with password `trikna-demo`. Review the citizen report on Alerts and Events.
3. Show the six overview KPIs and the laboratory crossing **TRIKNA-001**. Open the Simulation Lab, select **Critical flooding**, and start. Confirm local LED/buzzer and the corresponding expert alert. Acknowledge it and observe that it remains active until valid readings establish recovery.
4. Disconnect LoRa in Simulation Lab. Set water level above the demo critical threshold, then show the local warning and growing queue. After the configured stale timeout, the expert station becomes offline with unknown observed risk. Restore LoRa, then check history for the buffered original records.
5. Cut external power and simulate low battery. Check Device Health and confirm backup supply telemetry. Select the sensor disconnected scenario to demonstrate unknown crossing risk.
6. Run a mock forecast using seconds, switch to persistence and trend, then request REAL_MODEL with missing artifacts to demonstrate the unavailable state.
7. Export historical CSV. Print a station report. Select Arabic and show the RTL public form on a narrow screen. Reset in Simulation Lab to clear virtual controls and stop sampling while keeping stored history. Start again for the next demo.

Use `python -m simulator.main --help` to inspect standalone controls. Replay a fixture through the API using `python -m simulator.main --csv data/demo/sample.csv --speed 20`. Its timestamps are preserved, so historical rows are visible via date filters and do not supersede newer live observations.
