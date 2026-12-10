# Reproducing TRIKNA validation

Run these commands from the repository root in PowerShell. Use disposable Compose projects and fresh named volumes for browser tests, which write test telemetry and citizen reports. Keep the hardware deployment and its database separate.

## Backend and model

~~~powershell
docker build -f Dockerfile.backend -t trikna-backend-test .
$modelDir = (Resolve-Path models).Path
docker run --rm --network none --read-only --tmpfs /tmp -e PYTHONDONTWRITEBYTECODE=1 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e DATABASE_URL=sqlite:////tmp/trikna.db --mount "type=bind,source=$modelDir,target=/app/models,readonly" --entrypoint python trikna-backend-test -m pytest -q -p no:cacheprovider backend/tests
~~~

Tests cover the ingestion contract and authentication, timestamps, source isolation, deduplication, observed risk, the causal filter, feature order, score parity against saved reference vectors, confirmation resets, the HTTP actuator command and the public projection. SQLite is used by the backend test harness. Playwright below exercises Compose with PostgreSQL.

## Frontend build

On the host, install Node.js 24 and then run:

~~~powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
Push-Location frontend
npx.cmd playwright install chromium
Pop-Location
~~~

An existing compatible Chrome or Edge installation can be used by setting `PLAYWRIGHT_BROWSER` to its executable path. Omit the variable to use Playwright's installed Chromium.

## Browser tests in isolated Compose projects

Run in a fresh checkout or set up an override to suppress local `.env` files and inherited database settings. The following harness uses a new project and PostgreSQL volume per case, with ports **30630–30633** for the API and **30640–30643** for the frontend. Choose free ports if these are occupied. It generates ephemeral hardware credentials and runs the classifier both with and without its model artifact.

~~~powershell
$id = [guid]::NewGuid().ToString('N').Substring(0,8)
$scratch = Join-Path ([IO.Path]::GetTempPath()) "trikna-verify-$id"
New-Item -ItemType Directory -Path $scratch | Out-Null
$empty = Join-Path $scratch 'test.env'
$clean = Join-Path $scratch 'clean.yaml'
$missing = Join-Path $scratch 'missing.yaml'
[IO.File]::WriteAllText($empty, '')
@'
services:
  api:
    env_file: !reset []
  simulator:
    env_file: !reset []
'@ | Set-Content -Encoding ascii $clean
@'
services:
  api:
    environment:
      XGB_MODEL_DIR: /models/missing
'@ | Set-Content -Encoding ascii $missing

$env:POSTGRES_PASSWORD = 'trikna-demo-db'
$env:COMPOSE_DATABASE_URL = 'postgresql+psycopg://trikna:trikna-demo-db@db:5432/trikna'
$env:HARDWARE_DB_PASSWORD = [guid]::NewGuid().ToString('N')
$env:HARDWARE_DATABASE_URL = "postgresql+psycopg://trikna:$($env:HARDWARE_DB_PASSWORD)@db:5432/trikna_hardware"
$env:HARDWARE_JWT_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:HARDWARE_EXPERT_USER = 'expert'
$env:HARDWARE_EXPERT_PASSWORD = [guid]::NewGuid().ToString('N')
$env:HARDWARE_DEVICE_KEY = [guid]::NewGuid().ToString('N')
$env:HARDWARE_STATION_ID = 'TRIKNA-LAB'
$env:HARDWARE_STATION_NAME = 'Station A'
$env:HARDWARE_E2E_PASSWORD = $env:HARDWARE_EXPERT_PASSWORD
$env:HARDWARE_E2E_KEY = $env:HARDWARE_DEVICE_KEY

$cases = @('sim','hardware','classifier','missing')
for ($index = 0; $index -lt $cases.Count; $index++) {
    $case = $cases[$index]
    $project = "trikna-test-$case-$id"
    $options = @('--env-file',$empty,'-p',$project,'-f','docker-compose.yml','-f',$clean)
    $env:TRIKNA_API_PORT = 30630 + $index
    $env:TRIKNA_FRONTEND_PORT = 30640 + $index
    $env:TRIKNA_E2E_URL = "http://127.0.0.1:$env:TRIKNA_FRONTEND_PORT"
    $env:HARDWARE_PUBLIC_LAB_ENABLED = 'false'
    $env:HARDWARE_E2E_MODEL_MISSING = '0'
    $services = @('db','api','frontend')
    $spec = "$case.spec.ts"
    if ($case -eq 'sim') {
        $services += 'simulator'
        $spec = 'platform.spec.ts'
    } else {
        $options += @('-f','docker-compose.hardware.yml')
    }
    if ($case -eq 'classifier') { $env:HARDWARE_PUBLIC_LAB_ENABLED = 'true' }
    if ($case -eq 'missing') {
        $options += @('-f',$missing)
        $env:HARDWARE_E2E_MODEL_MISSING = '1'
        $spec = 'classifier.spec.ts'
    }
    try {
        docker compose @options up --build -d --wait @services
        if ($LASTEXITCODE -ne 0) { throw "Compose startup failed for $case" }
        if ($case -ne 'sim') {
            docker compose @options exec -T api python -m backend.app.provision
            if ($LASTEXITCODE -ne 0) { throw "Station provisioning failed for $case" }
        }
        npm.cmd --prefix frontend run test:e2e -- $spec --output (Join-Path $scratch $case)
        if ($LASTEXITCODE -ne 0) { throw "Playwright failed for $case" }
    } finally {
        docker compose @options down --volumes
    }
}
~~~

Run the harness in its own PowerShell session so the test environment variables are discarded when that session closes. The `down --volumes` command above targets only the randomly named test project. A classifier scenario is intentionally skipped in the complementary classifier configuration.

## Latest verified software results

Checked on December 10, 2026 with disposable projects and PostgreSQL volumes.

| Check | Result |
| --- | --- |
| Backend suite in a network-isolated container | **35 passed**. Starlette reported an HTTPX TestClient deprecation warning. |
| Docker frontend build | **Passed**, including TypeScript checking and the Vite production bundle. |
| Playwright with Chrome | **6 passed** across simulation, hardware monitoring, the real classifier with citizen publication enabled, and the missing-model configuration. |
| Fresh Compose volumes and hardware provisioning | **Passed**. Temporary databases were populated only by the test suite. |

## Physical checks

Use the [embedded setup guide](embedded-setup.md), [hardware checklist](hardware-validation.md) and [actuator command contract](actuator-command-contract.md) for measurements from actual devices. Browser fixtures establish software behavior, including the Wi-Fi/LoRa transport labels and citizen visibility. Radio failover, sensor calibration and physical actuator execution require bench trials.
