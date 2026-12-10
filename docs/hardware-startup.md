# Déploiement matériel TRIKNA sous Windows

La station logique `TRIKNA-LAB` reçoit les mesures de Station A, en Wi-Fi direct ou via le relais LoRa de Station B. L'équipe IoT gère les appareils et leur programmation. Le [contrat IoT](hardware-integration.md) décrit l'horloge locale, l'authentification et le format à transmettre à FastAPI.

| Paramètre | Valeur |
|---|---|
| Identifiant et nom | `TRIKNA-LAB`, `Station A` |
| Seuil d'avertissement provisoire | 4 cm |
| Seuil critique | 5 cm |
| Cadence configurée côté backend | 1 s |
| Hauteur physique du bac | 16,9 cm |
| Niveau maximal mesurable | 10 cm |
| Distance calibrée entre le capteur et le fond | 12 cm |

Le niveau d'eau correspond à la distance de référence moins la distance mesurée jusqu'à la surface. En Wi-Fi direct, envoyer `communication_mode: "WIFI_DIRECT"` et omettre les métriques radio, débit, pluie et batterie non mesurées. Le délai d'obsolescence est de **10 s** pour `TRIKNA-LAB`.

## Démarrer et enregistrer la station

Exécuter depuis la racine avec Docker Desktop démarré et Docker Compose 2.24.4 ou supérieur. Créer le fichier local une seule fois.

```powershell
if (!(Test-Path .env.hardware)) { Copy-Item .env.hardware.example .env.hardware }
notepad .env.hardware
```

Renseigner `HARDWARE_DB_PASSWORD`, `HARDWARE_JWT_SECRET`, `HARDWARE_EXPERT_PASSWORD` et `HARDWARE_DEVICE_KEY` avec quatre secrets distincts. Exécuter la commande suivante pour générer chaque secret. Le JWT requiert au moins 32 caractères.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(36))"
```

Renseigner `HARDWARE_DATABASE_URL=postgresql+psycopg://trikna:MOT_DE_PASSE_DB@db:5432/trikna_hardware` avec le même mot de passe que `HARDWARE_DB_PASSWORD`, encodé pour une URL si nécessaire. Conserver ce fichier local. Pour changer la calibration, modifier `HARDWARE_REFERENCE_DISTANCE_CM`, puis relancer les deux commandes ci-dessous pour charger la valeur et l'enregistrer.

```powershell
$hardware = @('--env-file', '.env.hardware', '-p', 'trikna-hardware', '-f', 'docker-compose.yml', '-f', 'docker-compose.hardware.yml')
docker compose @hardware up --build -d --wait
docker compose @hardware exec -T api python -m backend.app.provision
```

Pour mettre à jour une pile déjà déployée, réutiliser son nom de projet et son fichier `.env.hardware` afin de conserver le volume PostgreSQL. Avec le nom de projet de ce guide, exécuter les commandes suivantes depuis la racine.

```powershell
docker compose @hardware up --build -d --wait api frontend
docker compose @hardware ps
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/time'
Start-Process 'http://127.0.0.1:8080'
```

Les URL supposent les ports par défaut. Utiliser les ports configurés localement si nécessaire. La station déjà enregistrée est conservée dans PostgreSQL.

## Visibilité citoyenne pendant la démonstration

Pour la démonstration citoyenne, définir `HARDWARE_PUBLIC_LAB_ENABLED=true` dans `.env.hardware` avant la mise à jour de la pile. Le réglage est désactivé par défaut et s’applique uniquement à `TRIKNA-LAB`. La station conserve son statut de laboratoire.

## Accès depuis le réseau local

Identifier l'interface Wi-Fi ou Ethernet reliée au même réseau que l'ESP32.

```powershell
Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object InterfaceAlias, @{Name='IPv4';Expression={$_.IPv4Address.IPAddress}}, @{Name='Profil';Expression={$_.NetProfile.NetworkCategory}}
```

Sur un réseau de confiance configuré avec le profil Windows **Privé**, ouvrir PowerShell en administrateur. Autoriser le port TCP publié, uniquement pour le sous-réseau local et l'interface choisie. Adapter le port à `TRIKNA_API_PORT` et l'alias à la sortie précédente.

```powershell
$apiPort = 8000
$interface = 'Wi-Fi'
New-NetFirewallRule -DisplayName "TRIKNA API TCP $apiPort" -Direction Inbound -Action Allow -Protocol TCP -LocalPort $apiPort -Profile Private -InterfaceAlias $interface -RemoteAddress LocalSubnet
```

Depuis un autre appareil du même réseau, ouvrir `http://IP_DU_PC:8000/api/v1/health` dans le navigateur ou exécuter les commandes suivantes depuis un autre PC Windows.

```powershell
$pcIp = Read-Host 'Adresse IPv4 du PC Docker'
$apiPort = 8000
Test-NetConnection -ComputerName $pcIp -Port $apiPort
Invoke-RestMethod "http://${pcIp}:${apiPort}/api/v1/health"
```

Attendre `TcpTestSucceeded: True` puis `status=ok`, `source=HARDWARE`, `simulation_enabled=False`. Le port de l'API écoute sur les interfaces IPv4 du PC. PostgreSQL est accessible aux services Compose sur leur réseau interne. Le frontend reste accessible sur le PC. L'API utilise HTTP sur le LAN, où la clé circule en clair. Utiliser un réseau de confiance, sans redirection de port sur le routeur.

## Tester l'ingestion dans une base isolée

Créer `.env.hardware-test` depuis le modèle et configurer ce fichier avec quatre secrets distincts de ceux de la pile physique, selon la même procédure. Choisir `TRIKNA_API_PORT=28000` et `TRIKNA_FRONTEND_PORT=28080`. Garder `trikna_hardware` dans l'URL interne PostgreSQL. Le nom de projet `trikna-hardware-test` crée son propre réseau et son propre volume PostgreSQL.

```powershell
if (!(Test-Path .env.hardware-test)) { Copy-Item .env.hardware.example .env.hardware-test }
notepad .env.hardware-test
```

Après configuration du fichier, exécuter sur le PC Docker.

```powershell
$test = @('--env-file', '.env.hardware-test', '-p', 'trikna-hardware-test', '-f', 'docker-compose.yml', '-f', 'docker-compose.hardware.yml')
docker compose @test up --build -d --wait
docker compose @test exec -T api python -m backend.app.provision

$testKey = docker compose @test exec -T api printenv DEVICE_API_KEY
$messageId = 'wifi-test-' + [guid]::NewGuid().ToString('N')
$body = @{
    station_id = 'TRIKNA-LAB'
    source = 'HARDWARE'
    message_id = $messageId
    timestamp = [DateTime]::UtcNow.ToString('o')
    timestamp_origin = 'DEVICE_UTC'
    communication_mode = 'WIFI_DIRECT'
    water_level_cm = 5.2
    distance_cm = 6.8
    sensor_valid = $true
    red_led_active = $true
    local_alert_active = $true
    local_alert_state = 'CRITICAL'
    firmware_version = 'wifi-api-test'
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:28000/api/v1/telemetry' -ContentType 'application/json' -Headers @{ 'X-Device-Key' = $testKey } -Body $body
Remove-Variable testKey

@"
SELECT station_id, source, message_id, received_at,
       payload->>'water_level_cm' AS water_level_cm,
       payload->>'lora_connected' AS lora_connected
FROM telemetry WHERE message_id = '$messageId';
"@ | docker compose @test exec -T db psql -v ON_ERROR_STOP=1 -U trikna -d trikna_hardware

docker compose @test down
```

Sur une première insertion, la réponse HTTP 200 contient `duplicate=False` et `live=True`. La requête SQL doit retourner une ligne pour cet identifiant, avec un niveau de `5.2` et un état LoRa SQL `NULL`. Cette trame artificielle sert uniquement au test d'intégration dans le volume isolé. La règle pare-feu du port 8000 suffit à vérifier le LAN de la pile matérielle avec `/health`. Le POST de test reste local au PC Docker.
