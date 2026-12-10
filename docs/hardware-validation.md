# Recette de l'intégration IoT

L'équipe IoT prend en charge le montage, la calibration et la programmation des appareils. Cette recette vérifie leur interface avec le logiciel TRIKNA. Utiliser le [contrat IoT](hardware-integration.md) et la [pile de test isolée](hardware-startup.md).

| Scénario | Résultat attendu dans TRIKNA |
| --- | --- |
| Vérification réseau | Depuis le réseau de la station, `GET /api/v1/health` répond en mode `HARDWARE`. `GET /api/v1/time` fournit l'heure UTC du serveur même si le réseau local est privé d'Internet. |
| État initial | Le tableau de bord expert affiche une station logique et une télémétrie vide. La station laboratoire est absente de la carte publique. |
| Mesure Wi-Fi directe | La mesure apparaît dans l'historique, avec le timestamp d'acquisition, le trajet Wi-Fi direct et l'état de la commande LED si transmis. |
| Défaut de capteur | Une trame fraîche avec `sensor_valid: false` et un code de défaut préserve le trajet actif. Le risque peut devenir inconnu. |
| Relais LoRa | Une nouvelle mesure relayée affiche le trajet via Station B et les métriques radio disponibles. Une acquisition reçue par les deux chemins est stockée une seule fois. |
| Interruption et reprise | Après 10 secondes sans acquisition récente, `TRIKNA-LAB` devient déconnectée. Après une nouvelle mesure fraîche, le trajet déclaré réapparaît. |
| Retard et redémarrage | Une mesure retardée conserve son timestamp et ne remplace pas la dernière acquisition. Les identifiants restent uniques lors des redémarrages. |

Consigner séparément les résultats de la recette et ceux des essais physiques menés par l'équipe IoT.
