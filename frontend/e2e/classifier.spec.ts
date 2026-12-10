import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const missingModel = process.env.HARDWARE_E2E_MODEL_MISSING === '1'

async function login(page: Page) {
  await page.goto('/expert')
  await page.getByLabel('Identifiant').fill('expert')
  await page.getByLabel('Mot de passe').fill(process.env.HARDWARE_E2E_PASSWORD!)
  await page.getByRole('button', {name:'Se connecter'}).click()
  await page.getByRole('link', {name:'Prévisions IA'}).click()
  await expect(page.getByRole('heading', {name:'Prévisions IA',exact:true}).last()).toBeVisible()
}

async function acquire(request: APIRequestContext, timestamp: number, level: number | null) {
  const response = await request.post('/api/v1/telemetry', {
    headers:{'X-Device-Key':process.env.HARDWARE_E2E_KEY!},
    data:{
      station_id:'TRIKNA-LAB', source:'HARDWARE', message_id:randomUUID(),
      timestamp:new Date(timestamp).toISOString(), sensor_valid:level != null, water_level_cm:level,
      communication_mode:'WIFI_DIRECT', firmware_version:'ISOLATED-CLASSIFIER-E2E', boot_id:'classifier-e2e',
      ...(level == null ? {fault_code:'NO_ECHO'} : level >= 5 ? {local_alert_state:'CRITICAL'} : {}),
    }
  })
  expect(response.ok()).toBeTruthy()
}

function field(page: Page, name: string) {
  return page.getByText(name, {exact:true}).locator('..').locator('dd')
}

test.beforeEach(() => {
  test.skip(!process.env.HARDWARE_E2E_KEY || !process.env.HARDWARE_E2E_PASSWORD, 'Requires a disposable hardware stack')
})

test('real XGBoost forecasts, confirmation, history and communication states', async ({page, request}) => {
  test.skip(missingModel, 'Requires the actual trained artifact')
  await login(page)
  const citizen = process.env.HARDWARE_PUBLIC_LAB_ENABLED === 'true' ? await page.context().newPage() : null
  const station = citizen?.locator('.public-station')
  if (citizen && station) {
    await citizen.goto('/')
    await expect(station.getByText('Station A',{exact:true})).toBeVisible()
    await expect(station.getByText('Indisponible',{exact:true})).toHaveCount(2)
    await expect(station.getByText('Inconnu',{exact:true})).toHaveCount(2)
  }
  await expect(field(page,'État du modèle')).toHaveText('Modèle disponible')
  await expect(field(page,'État de la prédiction')).toHaveText('Station déconnectée')
  for (const label of ['Alerte locale déclarée','Commande IA · LED rouge','Commande IA · buzzer',
    'Exécution physique','Modèle','Hypothèse météo fixe']) {
    await expect(page.getByText(label,{exact:true})).toHaveCount(0)
  }
  await expect(page.getByText(/40 mm\/h|C_22_masquage_pluie|sha256:/)).toHaveCount(0)
  await expect(field(page,'Horizon de prédiction')).toHaveText('30 s')
  await expect(field(page,'Seuil critique')).toHaveText('5 cm')
  await expect(page.getByRole('button', {name:'Générer une prévision'})).toHaveCount(0)
  await expect(page.getByLabel('Horizons')).toHaveCount(0)

  const start = Date.now()-21000
  await acquire(request, start+19000, 2.38)
  await expect(field(page,'État de la prédiction')).toHaveText('Collecte des 21 valeurs filtrées')
  for (let i=0; i<19; i++) await acquire(request, start+i*1000, 2+i*.02)
  await acquire(request, start+20000, 2.4)
  await expect(field(page,'État de la prédiction')).toHaveText('Prédiction disponible')
  await expect(field(page,'Score de risque actuel')).toContainText('56,6')
  await expect(field(page,'Compteur de confirmation')).toHaveText('0/3')
  await expect(field(page,'Niveau de risque anticipé')).toHaveText('Modéré')
  await acquire(request, start+21000, 2.42)
  await expect(field(page,'État de la prédiction')).toHaveText('Risque détecté · confirmation en cours')
  await expect(field(page,'Compteur de confirmation')).toHaveText('1/3')
  await expect(field(page,'Niveau de risque anticipé')).toHaveText(/Élevé|Critique/)
  await acquire(request, start+22000, 2.44)
  await expect(field(page,'Compteur de confirmation')).toHaveText('2/3')
  await acquire(request, start+23000, 2.46)
  await expect(field(page,'État de la prédiction')).toHaveText('Alerte anticipée confirmée')
  await expect(field(page,'Compteur de confirmation')).toHaveText('3/3')
  await expect(field(page,'Alerte anticipée')).toHaveText('Confirmée')
  if (station) {
    await expect(station.getByText('Alerte anticipée confirmée',{exact:true})).toBeVisible({timeout:6500})
    await expect(station.getByText('Risque anticipé',{exact:true}).locator('..')).toContainText(/Élevé|Critique/)
    await expect(station.getByText('Niveau d’eau actuel',{exact:true}).locator('..')).toContainText('2,46 cm')
  }
  await expect(field(page,'Dernière prédiction avec score')).not.toHaveText('—')
  await expect(field(page,'Seuil de classification')).toContainText('59')
  await expect(page.getByRole('img', {name:'Graphique de l’historique des scores de risque'})).toBeVisible()

  await page.getByRole('link', {name:'Vue d’ensemble'}).click()
  await expect(page.getByRole('heading', {name:'Risque anticipé par l’IA à 30 secondes'})).toBeVisible()
  await page.getByRole('link', {name:'Suivi en direct'}).click()
  await expect(page.getByRole('heading', {name:'Risque anticipé par l’IA à 30 secondes'})).toBeVisible()
  await expect(page.getByText('Risque observé', {exact:true})).toBeVisible()
  await page.getByRole('link', {name:'Prévisions IA'}).click()

  await acquire(request, Date.now(), 5.2)
  await expect(field(page,'État de la prédiction')).toHaveText('Seuil critique déjà atteint')
  await expect(field(page,'Score de risque actuel')).toHaveText('—')
  await expect(field(page,'Niveau de risque anticipé')).toHaveText('Inconnu')
  await expect(page.getByRole('img', {name:'Graphique de l’historique des scores de risque'})).toBeVisible()
  await page.getByRole('link', {name:'Alertes et événements'}).click()
  await expect(page.getByText('Alerte anticipée IA', {exact:true})).toBeVisible()
  await expect(page.getByText('Risque anticipé à l’ouverture', {exact:false}).first()).toContainText(/Élevé|Critique/)
  await expect(page.getByText('Alerte critique observée', {exact:true})).toBeVisible()

  await page.routeWebSocket('**/ws/monitoring', socket => socket.close())
  await page.getByRole('link', {name:'Prévisions IA'}).click()
  await page.reload()
  await expect(field(page,'État de la prédiction')).toHaveText('Seuil critique déjà atteint')
  await acquire(request, Date.now(), null)
  await expect(field(page,'État de la prédiction')).toHaveText('Capteur en défaut', {timeout:9000})
  await expect(field(page,'Score de risque actuel')).toHaveText('—')
  await page.getByRole('button', {name:'EN', exact:true}).click()
  await expect(field(page,'Forecast status')).toHaveText('Sensor fault')
  await page.getByRole('button', {name:'عربي', exact:true}).click()
  await expect(page.locator('html')).toHaveAttribute('dir','rtl')
  await expect(field(page,'حالة التوقع')).toHaveText('عطل في المستشعر')
})

test('missing model shows explicit availability and no current score', async ({page, request}) => {
  test.skip(!missingModel, 'Requires an isolated stack without model artifacts')
  await login(page)
  await acquire(request, Date.now(), 2)
  await expect(field(page,'État de la prédiction')).toHaveText('Modèle indisponible')
  await expect(field(page,'État du modèle')).toHaveText('Modèle indisponible')
  await expect(field(page,'Score de risque actuel')).toHaveText('—')
  await expect(page.getByRole('img', {name:'Graphique de l’historique des scores de risque'})).toHaveCount(0)
})
