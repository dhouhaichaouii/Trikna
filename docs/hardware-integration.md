# Contrat de communication avec l'équipe IoT

FastAPI reçoit les acquisitions de `TRIKNA-LAB` en Wi-Fi direct ou via Station B. Station B relaie les acquisitions de Station A sous le même identifiant logique. Le [guide de démarrage](hardware-startup.md) couvre Docker, le pare-feu et les essais dans une base isolée.

## Heure locale

`GET /api/v1/time` est accessible sans authentification sur le réseau local. Il renvoie `{"unix_time_ms": 1796901402711}` à titre d'exemple, avec `Cache-Control: no-store`. La valeur représente l'horloge UTC du serveur en millisecondes. Horodater la mesure au moment de l'acquisition, après synchronisation, et conserver son heure lors des retransmissions.

## Télémétrie v1.0

Envoyer un objet JSON à `POST /api/v1/telemetry` avec les en-têtes `Content-Type: application/json` et `X-Device-Key: <clé de TRIKNA-LAB>`. La clé est fournie par le responsable de la pile matérielle. Elle reste distincte du JWT du dashboard.

```json
{
  "schema_version": "1.0",
  "station_id": "TRIKNA-LAB",
  "source": "HARDWARE",
  "message_id": "a17be834-42",
  "timestamp": "2026-12-10T10:00:00.123Z",
  "timestamp_origin": "DEVICE_UTC",
  "sensor_valid": true,
  "distance_cm": 6.8,
  "water_level_cm": 5.2,
  "red_led_active": true,
  "local_alert_active": true,
  "local_alert_state": "CRITICAL",
  "firmware_version": "trikna-esp32-wifi-1",
  "communication_mode": "WIFI_DIRECT"
}
```

Les champs requis sont `station_id`, `source`, `message_id`, `timestamp`, `sensor_valid` et `firmware_version`. Un capteur valide requiert `water_level_cm` en cm. En cas de défaut, envoyer `sensor_valid: false` et, selon le cas, `fault_code: "NO_ECHO"` ou `"OUT_OF_RANGE"`. Omettre les mesures invalides ou non disponibles. `red_led_active` décrit la commande de la LED. `boot_id`, `sequence` et `device_uptime_ms` peuvent documenter le démarrage et la séquence. Le serveur refuse les champs inconnus et les timestamps de mesure de plus de 30 secondes dans le futur. Le [schéma Pydantic](../backend/app/schema.py) et `GET /openapi.json` décrivent les types et limites complets.

| Champ | Règle |
|---|---|
| `communication_mode` | `WIFI_DIRECT` pour le Wi-Fi direct ou `LORA_RELAY` pour un relais par Station B. L'omission et `null` restent acceptés. |
| `lora_module_detected` | Booléen JSON facultatif et nullable. Envoyer `true` si Station A a détecté son SX1278, `false` si le contrôle a échoué, ou omettre le champ / envoyer `null` si le résultat est inconnu. En relais, transmettre le résultat de Station A. |
| `rssi_dbm`, `snr_db` | Facultatifs. Envoyer uniquement les valeurs mesurées, respectivement en dBm et en dB. |
| `radio_received_at`, `gateway_received_at` | Horodatages facultatifs avec fuseau. L'heure de réception radio doit être égale ou postérieure à celle de la mesure. |
| `timestamp_origin` | `DEVICE_UTC` si l'heure vient de l'appareil ou `RECEIVER_ESTIMATED` si elle a été estimée par le récepteur. |

Le relais conserve le même `station_id`, `message_id` et `timestamp` pour une acquisition. Le backend déduplique par station, source et identifiant de message. La première trame acceptée conserve son trajet. Une insertion répond HTTP 200 avec `message_id`, `duplicate` et `live`. Une mesure retardée peut être stockée avec `live: false`. Le serveur ajoute son propre `received_at`.

## État affiché

Les snapshots expert exposent `communication_state`. Cet état vaut `WIFI_DIRECT` ou `LORA_RELAY` selon la dernière acquisition fraîche, `UNKNOWN` si le trajet manque, ou `DISCONNECTED` si aucune acquisition n'est disponible ou si la dernière date d'au moins **10 secondes**. Un capteur en défaut peut continuer à communiquer. Les deux derniers états sont calculés par FastAPI et sont rejetés en entrée comme valeurs de `communication_mode`.

Les snapshots expert exposent également `lora_module_detected` au premier niveau. Il reprend le résultat déclaré par la dernière acquisition fraîche, avec `null` si le champ manque ou si l’acquisition est périmée. L’historique conserve la déclaration d’origine. Le résultat du contrôle du SX1278 est indépendant du trajet `communication_mode` et de l’état de liaison `lora_connected`.

Pour le profil `TRIKNA-LAB`, la référence calibrée est de **12 cm** et le niveau maximal mesurable de **10 cm**. En lecture matérielle, `water_level_cm` reste le niveau brut enregistré. FastAPI calcule `water_level_filled_cm`, `water_level_filtered_cm`, `is_imputed` et `rise_rate_cm_per_min` à partir de l'historique. Ces champs dérivés sont disponibles en lecture et en CSV sans modifier le schéma d'ingestion.

Le calcul traite les acquisitions dans l'ordre temporel, à raison de la première acquisition par seconde UTC. Il propage la dernière valeur valide sur deux cases manquantes au maximum, puis prend la médiane causale des trois dernières valeurs disponibles du segment. Une interruption de plus de deux cases manquantes ou un changement de démarrage détecté réinitialise la fenêtre. La vitesse vaut 60 fois la différence de niveau filtré entre les deux cases successives. Elle est indisponible si la case actuelle est imputée, si la mesure est invalide, si le filtre vient de redémarrer ou si le snapshot est périmé. Les cases manquantes servent au calcul interne. Les historiques continuent à retourner uniquement les acquisitions reçues.

Le buzzer est affiché comme une commande déclarée via `local_alert_active`.

L'ancienne passerelle série est documentée séparément dans le [guide logiciel de la passerelle](../gateway/README.md).
