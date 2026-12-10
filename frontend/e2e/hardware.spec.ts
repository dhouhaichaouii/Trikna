import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test('hardware lab profile updates from authenticated telemetry', async ({ page, request }) => {
  test.skip(!process.env.HARDWARE_E2E_KEY || !process.env.HARDWARE_E2E_PASSWORD, 'Requires a disposable hardware stack')
  const station = 'TRIKNA-LAB'
  await page.goto('/expert')
  await page.getByLabel('Identifiant').fill('expert')
  await page.getByLabel('Mot de passe').fill(process.env.HARDWARE_E2E_PASSWORD!)
  await page.getByRole('button', { name:'Se connecter' }).click()
  await expect(page.getByRole('heading', { name:'Vue d’ensemble' })).toBeVisible()
  await expect(page.getByText('Vitesse de variation filtrée', { exact:true })).toBeVisible()
  await expect(page.getByRole('link', { name:'Laboratoire de simulation' })).toHaveCount(0)
  await expect(page.getByText('En direct', { exact:false }).first()).toBeVisible()
  const acquired = Date.now() - 2000
  const previous = await request.post('/api/v1/telemetry', {
    headers:{'X-Device-Key':process.env.HARDWARE_E2E_KEY!},
    data:{station_id:station,message_id:randomUUID(),timestamp:new Date(acquired).toISOString(),
      water_level_cm:7.9,distance_cm:4.1,sensor_valid:true,source:'HARDWARE',
      communication_mode:'WIFI_DIRECT',firmware_version:'SOFTWARE-TEST-FIXTURE'}
  })
  expect(previous.ok()).toBeTruthy()
  const response = await request.post('/api/v1/telemetry', {
    headers:{'X-Device-Key':process.env.HARDWARE_E2E_KEY!},
    data:{station_id:station,message_id:randomUUID(),timestamp:new Date(acquired+1000).toISOString(),water_level_cm:8.4,
      distance_cm:3.6, sensor_valid:true, local_alert_state:'CRITICAL', local_alert_active:true, red_led_active:true,
      communication_mode:'WIFI_DIRECT', firmware_version:'SOFTWARE-TEST-FIXTURE', source:'HARDWARE'}
  })
  expect(response.ok()).toBeTruthy()
  await expect(page.locator('.kpi-value').filter({hasText:((7.9+8.4)/2).toFixed(1)})).toBeVisible()
  await page.getByRole('link', { name:'Suivi en direct' }).click()
  await expect(page.getByText('Commande LED rouge')).toBeVisible()
  await expect(page.getByText('Commande du buzzer')).toBeVisible()
  await expect(page.getByText('Commande déclarée · sans retour physique')).toBeVisible()
  await expect(page.getByText('15 cm/min · Montée', { exact:true })).toBeVisible()
  await expect(page.getByText('Niveau d’eau brut', { exact:true }).locator('..')).toContainText('8.4 cm')
  await expect(page.getByText('3.6 cm', { exact:true })).toBeVisible()
  await expect(page.getByRole('heading', { name:'Débit' })).toHaveCount(0)
  const fault = await request.post('/api/v1/telemetry', {
    headers:{'X-Device-Key':process.env.HARDWARE_E2E_KEY!},
    data:{station_id:station,message_id:randomUUID(),timestamp:new Date(acquired+2000).toISOString(),
      sensor_valid:false,fault_code:'NO_ECHO',communication_mode:'WIFI_DIRECT',
      firmware_version:'SOFTWARE-TEST-FIXTURE',source:'HARDWARE'}
  })
  expect(fault.ok()).toBeTruthy()
  await expect(page.getByText('Niveau d’eau filtré', { exact:true }).locator('..')).toContainText('Valeur imputée')
  await expect(page.getByText('Vitesse de variation filtrée', { exact:true }).locator('..')).toContainText('—')
  await page.routeWebSocket('**/ws/monitoring', socket => socket.close())
  await page.reload()
  await expect(page.getByText('Connexion directe indisponible. Nouvelle tentative…')).toBeVisible()
  const pollingResponse = await request.post('/api/v1/telemetry', {
    headers:{'X-Device-Key':process.env.HARDWARE_E2E_KEY!},
    data:{station_id:station,message_id:randomUUID(),timestamp:new Date().toISOString(),water_level_cm:8.2,
      distance_cm:3.8,sensor_valid:true,communication_mode:'WIFI_DIRECT',
      firmware_version:'SOFTWARE-TEST-FIXTURE',source:'HARDWARE'}
  })
  expect(pollingResponse.ok()).toBeTruthy()
  await expect(page.locator('dl').getByText('Niveau d’eau brut', { exact:true }).locator('..'))
    .toContainText('8.2 cm', {timeout:9000})
  await page.goto('/expert/simulation')
  await expect(page).toHaveURL(/\/expert\/?$/)
  await expect(page.getByRole('heading',{name:'Vue d’ensemble'})).toBeVisible()
  await page.goto('/')
  await expect(page.getByText('Aucune station publique disponible')).toBeVisible()
  await expect(page.getByRole('link',{name:'Signaler un danger'})).toBeVisible()
  await page.getByRole('link',{name:'Carte des crues'}).last().click()
  await expect(page.locator('.leaflet-container')).toBeVisible()
  await expect(page.getByText('Aucune station publique disponible')).toBeVisible()
})
