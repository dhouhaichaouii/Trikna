# Recette de l'intégration IoT

L'équipe IoT prend en charge le montage, la calibration et la programmation des appareils. Cette recette vérifie leur interface avec le logiciel TRIKNA. Utiliser le [contrat IoT](hardware-integration.md) et la [pile de test isolée](hardware-startup.md).

| Scénario | Résultat attendu dans TRIKNA |
| --- | --- |
| Vérification réseau | Depuis le réseau de la station, `GET /api/v1/health` répond en mode `HARDWARE`. `GET /api/v1/time` fournit l'heure UTC du serveur même si le réseau local est privé d'Internet. |
| État initial | Le tableau de bord expert affiche une station logique et une télémétrie vide. La station laboratoire est absente de la liste des stations publiques. |
| Mesure Wi-Fi directe | La mesure apparaît dans l'historique, avec le timestamp d'acquisition, le trajet Wi-Fi direct et l'état de la commande LED si transmis. |
| Défaut de capteur | Une trame fraîche avec `sensor_valid: false` et un code de défaut préserve le trajet actif. Le risque peut devenir inconnu. |
| Relais LoRa | Une nouvelle mesure relayée affiche le trajet via Station B et les métriques radio disponibles. Une acquisition reçue par les deux chemins est stockée une seule fois. |
| Interruption et reprise | Après 10 secondes sans acquisition récente, `TRIKNA-LAB` devient déconnectée. Après une nouvelle mesure fraîche, le trajet déclaré réapparaît. |
| Retard et redémarrage | Une mesure retardée conserve son timestamp et ne remplace pas la dernière acquisition. Les identifiants restent uniques lors des redémarrages. |

Consigner séparément les résultats de la recette et ceux des essais physiques menés par l'équipe IoT.

## Checklist physique avant démonstration

- [ ] Mettre le PC et les deux ESP32 sur le même réseau local. Depuis un téléphone, vérifier `/api/v1/health` et `/api/v1/time` via l’adresse IPv4 du PC, y compris avec Internet coupé et le Wi-Fi maintenu.
- [ ] Démarrer A et vérifier le flux `WIFI_DIRECT`, le niveau brut, le niveau filtré et les timestamps. Comparer le niveau à une hauteur connue. Vérifier la LED rouge et le buzzer à partir de 5 cm.
- [ ] Laisser B connecté au Wi-Fi, couper le Wi-Fi de A et vérifier le passage à `LORA_RELAY` avec une acquisition fraîche. Vérifier RSSI et SNR si B les renseigne. Rétablir le Wi-Fi de A et vérifier le retour à `WIFI_DIRECT`.
- [ ] Faire acheminer une même acquisition par les deux chemins avec les mêmes identifiants et timestamp. Vérifier une seule ligne en historique et au CSV.
- [ ] Interrompre les deux chemins plus de 10 secondes et vérifier `DISCONNECTED`. Rétablir le flux puis provoquer un défaut du capteur. Vérifier que le trajet reste visible pendant la réception de trames fraîches et que la prévision courante est indisponible.
- [ ] Redémarrer A et vérifier la reprise de l’acquisition et de l’inférence après reconstitution de l’historique. Vérifier l’horizon de 30 s et la différence entre alerte anticipée IA et alerte critique observée.
