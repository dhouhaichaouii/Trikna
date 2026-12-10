# Commande IA de Station A

L’ESP32 continue d’envoyer le [JSON de télémétrie existant](hardware-integration.md) à `POST /api/v1/telemetry` avec `X-Device-Key`. En mode HARDWARE, avec XGBoost configuré pour `TRIKNA-LAB`, la réponse HTTP 200 conserve `message_id` (chaîne), `duplicate` et `live` (booléens), et ajoute `actuator_command` (objet ou `null`). Le batch conserve son contrat. Les deux chemins Wi-Fi direct et relais LoRa utilisent le même échange HTTP.

## Exemple actif

```json
{
  "message_id": "sample-41",
  "duplicate": false,
  "live": true,
  "actuator_command": {
    "command_id": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "station_id": "TRIKNA-LAB",
    "predicted_risk_level": "HIGH",
    "predicted_alert_active": true,
    "red_led_requested": true,
    "buzzer_requested": true,
    "issued_at": "2026-12-10T12:00:00.500000+00:00",
    "expires_at": "2026-12-10T12:00:05.000000+00:00",
    "validity_ms": 5000,
    "input_timestamp": "2026-12-10T12:00:00.000000+00:00",
    "boot_id": "boot-a"
  }
}
```

## Exemple inactif

```json
{
  "message_id": "sample-42",
  "duplicate": false,
  "live": true,
  "actuator_command": {
    "command_id": "d4735e3a265e16eee03f59718b9b5d03019c07d8b6c51f90da3a666eec13ab35",
    "station_id": "TRIKNA-LAB",
    "predicted_risk_level": "MODERATE",
    "predicted_alert_active": false,
    "red_led_requested": false,
    "buzzer_requested": false,
    "issued_at": "2026-12-10T12:00:01.500000+00:00",
    "expires_at": "2026-12-10T12:00:06.000000+00:00",
    "validity_ms": 5000,
    "input_timestamp": "2026-12-10T12:00:01.000000+00:00",
    "boot_id": "boot-a"
  }
}
```

`command_id` est une chaîne hexadécimale opaque. `station_id`, `predicted_risk_level` et les trois timestamps UTC sont des chaînes. Les trois indicateurs sont des booléens. `validity_ms` est un entier et `boot_id` est une chaîne ou `null`. `input_timestamp` désigne l’acquisition du score et `issued_at` l’heure de calcul de la prédiction.

## Activation et validité

Le risque anticipé est `NORMAL` sous 30 %, `MODERATE` à partir de 30 %, `HIGH` à partir du seuil exact des métadonnées (actuellement affiché à 59 %) et `CRITICAL` à partir de 80 %. Les bornes de 30 % et de 80 % sont opérationnelles. Un score absent ou invalide donne `UNKNOWN` dans les réponses de prévision. L’activation exige une prédiction opérationnelle `HIGH` ou `CRITICAL` et la troisième confirmation existante. Le risque observé conserve ses propres seuils et règles.

`ACTUATOR_COMMAND_VALIDITY_MS` configure la durée maximale depuis l’acquisition, de 1 à 10 000 ms. La valeur par défaut est 5 000 ms. La latence d’inférence et de transport réduit la durée restante. `expires_at` est l’échéance absolue. Une réponse répétant la même décision conserve son identifiant et ses timestamps.

Le worker calcule la décision en arrière-plan. Une réponse peut reprendre la décision de la seconde d’acquisition précédente pendant que le worker traite la nouvelle trame, tant que la décision est valide et que les acquisitions sont compatibles avec le même démarrage. Un doublon, une acquisition retardée, une prédiction expirée, un défaut capteur ou une indisponibilité de modèle peut donner `actuator_command: null`. Une valeur `null` n’apporte aucune nouvelle décision. La dernière contribution IA expire à son échéance initiale.

## Intégration firmware à réaliser

1. Station A valide l’identifiant de station, la structure et l’échéance à l’aide de son horloge UTC synchronisée. Elle rejette une commande déjà expirée, une décision antérieure à son démarrage ou un `boot_id` différent du sien. Sans heure valide, la contribution IA reste inactive.
2. Dans le démarrage courant, A ignore les `command_id` répétés et les décisions dont `input_timestamp` est inférieur ou égal au dernier timestamp accepté. Après acceptation, convertir le temps restant jusqu’à `expires_at` en échéance monotone locale. Une répétition ne remet jamais le compteur à zéro. Repartir avec la contribution IA inactive au redémarrage.
3. A applique une commande inactive uniquement à la contribution IA. La contribution locale continue de fonctionner pendant les pannes réseau, la désynchronisation et l’expiration de la commande. Conserver la politique locale prévue pour les défauts capteur.

```cpp
bool alarmActive = physicalAlert || predictedAlert;
```

4. En relais, B transmet à A la décision de la réponse HTTP en préservant son identifiant, sa station, son démarrage et ses timestamps. B ne recalcule ni la commande ni sa durée. A applique les mêmes contrôles de validité et d’ordre. Le format radio et le mécanisme de retransmission sont à implémenter par l’équipe IoT.

Les champs locaux de télémétrie décrivent les commandes déclarées par le firmware. Ils ne constituent pas un retour physique attestant l’exécution d’une commande IA. Le tableau de bord affiche cette exécution comme non confirmée.

## Recette physique

- Produire trois prédictions confirmées sous 5 cm. Vérifier séparément la réponse HTTP, la LED rouge et le buzzer.
- Vérifier qu’une ou deux confirmations laissent la contribution IA inactive et qu’un score faible désactive cette contribution après une décision plus récente.
- Couper le backend ou retarder une réponse au-delà de son échéance. Vérifier l’extinction de la contribution IA seule. Maintenir un niveau réel d’au moins 5 cm et vérifier la protection physique autonome.
- Rejouer une commande répétée, une commande ancienne et une commande d’un démarrage antérieur. Vérifier que leur réception ne prolonge pas la contribution IA.
- Vérifier le défaut capteur et le retour du réseau. Lorsque le relais descendant est disponible, refaire les essais en coupant le Wi-Fi de A et en conservant le Wi-Fi de B.
