# Windows USB serial gateway

Run from the repository root after starting the hardware Compose stack and provisioning the laboratory station. Connect the **receiving** ESP32 by USB and close any serial monitor using its COM port.

```powershell
python -m venv .venv-gateway
.\.venv-gateway\Scripts\python.exe -m pip install -r gateway/requirements.txt
.\.venv-gateway\Scripts\python.exe -m serial.tools.list_ports -v
Copy-Item gateway/.env.example gateway/.env
notepad gateway/.env
.\.venv-gateway\Scripts\python.exe -m gateway.main
```

Set `TRIKNA_COM_PORT`, `TRIKNA_SERIAL_BAUD` to the receiver's actual baud rate, `TRIKNA_STATION_ID` to the provisioned station, and `TRIKNA_DEVICE_KEY` to the same secret as `HARDWARE_DEVICE_KEY` in the hardware Compose environment. Adjust port 8000 in `TRIKNA_API_URL` if overridden. Start one gateway process per receiver.

The receiver's lines starting with `#` are diagnostics. The gateway accepts JSON objects tagged `trikna.telemetry.v1`. It synchronizes the receiver clock from the Windows UTC clock every five seconds. The receiver timestamps the end of reception with its synchronized monotonic clock. The gateway subtracts the transmitter's elapsed processing time and the estimated LoRa airtime. The resulting measurement timestamp is marked `RECEIVER_ESTIMATED`. Keep the Windows clock synchronized. Clock granularity, serial synchronization latency and radio polling limit the estimate. The receiver drops telemetry when its synchronization is older than 15 seconds. It does not fabricate a timestamp from delayed USB or HTTP arrival.

Each accepted serial record is written to `gateway/outbox.db` before HTTP delivery. The outbox survives process restarts. A separate delivery loop preserves the message ID and timestamps on retry. HTTP 400/409/413/422 rejection records remain in the outbox with an error and are skipped. Other HTTP failures are retried and logged, including configuration errors such as 401 or 404. The backend deduplicates by station, source and message ID. Radio packets missed before reaching the receiver are not recoverable by the gateway. The firmware template uses periodic unacknowledged LoRa telemetry.
