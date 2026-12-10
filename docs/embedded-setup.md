# Embedded setup and bench validation

The IoT team maintains the Arduino firmware separately. Obtain the current Station A and Station B sketches, their configuration templates and the library versions pinned for that release. The GitHub repository supports backend and dashboard deployment on its own. Flashing the physical devices requires those external sketches.

## Equipment and GPIO references

Station A uses an ESP32, HC-SR04, red LED, buzzer and SX1278 radio. Station B uses an ESP32 and an SX1278 radio. Use a common ground, a suitable current-limiting resistor for the LED and a driver appropriate to the buzzer. A 5 V HC-SR04 ECHO signal needs level shifting before connection to the ESP32 input. Power the SX1278 at 3.3 V and connect a suitable antenna before transmission.

| Signal | Station A prototype wiring | Station B supplied relay sketch |
| --- | ---: | ---: |
| HC-SR04 TRIG | GPIO 17 | — |
| HC-SR04 ECHO | GPIO 16 | — |
| Red LED | GPIO 5 | — |
| Buzzer | GPIO 18 | — |
| SX1278 SCK | GPIO 14 | GPIO 18 |
| SX1278 MISO | GPIO 27 | GPIO 19 |
| SX1278 MOSI | GPIO 26 | GPIO 23 |
| SX1278 CS / NSS | GPIO 25 | GPIO 5 |
| SX1278 RESET | GPIO 33 | GPIO 14 |
| SX1278 DIO0 | GPIO 32 | GPIO 26 |

The A reference comes from the supplied prototype pinout. The B reference comes from the externally supplied `nexus_station_b.zip`. Verify the pinout against the exact revision and board before wiring.

## Build and flash

1. Install Arduino IDE and **esp32 by Espressif Systems** from Boards Manager. The supplied B guide specifies ESP32 core **3.x**. Select the board and port that match the hardware.
2. Install **WiFiManager** by tzapu for sketches that use the configuration portal, and **LoRa** by Sandeep Mistry for the supplied B relay. SPI, WiFi, HTTPClient and Preferences are provided by the ESP32 Arduino core. Verify the A sketch's includes and release instructions for any additional libraries. Exact third-party versions are not pinned in this repository.
3. Open each sketch from its own folder, supply its private settings using the IoT team's template, then use **Verify** and **Upload** in Arduino IDE. USB can be used for flashing and serial diagnostics. The runtime telemetry paths are Wi-Fi and LoRa.
4. Configure the local Wi-Fi and the API base URL. Supply the configured `X-Device-Key` through the private configuration mechanism provided with the sketch. Use the PC's LAN IPv4 address and configured API port. Keep `TRIKNA-LAB` as the logical station ID on the direct and relay paths.
5. Verify that Station A can obtain UTC time from `GET /api/v1/time` before it timestamps an acquisition. The firmware must preserve the acquisition timestamp and message ID through retries and relaying.

## Network access

On the Docker PC, identify the Wi-Fi or Ethernet interface with the gateway used by the ESP32.

~~~powershell
Get-NetIPConfiguration | Where-Object IPv4DefaultGateway |
  Select-Object InterfaceAlias, @{Name='IPv4';Expression={$_.IPv4Address.IPAddress}}
~~~

From a second device on the same Wi-Fi, open `http://PC_LAN_IP:8000/api/v1/health` and `http://PC_LAN_IP:8000/api/v1/time`. Use the value of `TRIKNA_API_PORT` if it differs. If Windows requires an inbound rule, use an elevated PowerShell session on a trusted **Private** network.

~~~powershell
$apiPort = 8000
$interface = Read-Host 'LAN interface alias from Get-NetIPConfiguration'
New-NetFirewallRule -DisplayName "TRIKNA API TCP $apiPort" -Direction Inbound -Action Allow -Protocol TCP -LocalPort $apiPort -Profile Private -InterfaceAlias $interface -RemoteAddress LocalSubnet
~~~

The hardware API uses HTTP on the trusted LAN. Keep the device key private and avoid forwarding the API port from the internet.

## Acceptance checks

| Scenario | Expected behavior and validation scope |
| --- | --- |
| Direct Wi-Fi | A acquires approximately once a second. Verify HTTP 200, a fresh timestamp, a plausible level and `WIFI_DIRECT` in Expert. Compare the HC-SR04 reading with a reference height. |
| Local alarm | Raise the water to at least 5 cm, then lower it according to the firmware's recovery rule. Check red LED and 2 kHz buzzer behavior, including while the backend is unavailable. The dashboard cannot attest to physical actuation. |
| Backup relay | Use matching radio frequency, bandwidth, spreading factor, coding rate, sync word and frame version. Keep B on Wi-Fi, interrupt A's direct link, verify a real radio reception at B and a fresh `LORA_RELAY` record under `TRIKNA-LAB`. Recover Wi-Fi and check the return path. |
| Retries and faults | Send an acquisition through both paths and verify one stored record. Stop both paths for 10 seconds to check disconnected status. Then send fresh fault telemetry to distinguish a sensor defect from a communication loss. |
| AI downlink | Inspect the HTTP response for a confirmed command, its identity and expiry in isolated tests. Applying that command on A and forwarding it from B to A over radio require firmware integration and bench validation. The intended alarm combines the local and AI contributions with a logical OR. |

The supplied Station B sketch includes a relay parser and an HTTP uplink. That sketch's guide records no compile or bench test for its revision. Software tests verify that the backend accepts direct and relayed acquisitions. A current Arduino build, physical radio failover, and actuator execution still need their own evidence.

See the [telemetry contract](hardware-integration.md), [actuator contract](actuator-command-contract.md) and [two-ESP32 checklist](hardware-validation.md).
