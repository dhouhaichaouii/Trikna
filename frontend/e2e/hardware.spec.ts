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
  await expect(page.getByText('Vitesse de montée', { exact:true })).toBeVisible()
  await expect(page.getByRole('link', { name:'Laboratoire de simulation' })).toHaveCount(0)
  await expect(page.getByText('En direct', { exact:false }).first()).toBeVisible()
  const response = await request.post('/api/v1/telemetry', {
    headers:{'X-Device-Key':process.env.HARDWARE_E2E_KEY!},
    data:{station_id:station,message_id:randomUUID(),timestamp:new Date().toISOString(),water_level_cm:13.4,
      distance_cm:9.6, sensor_valid:true, local_alert_state:'CRITICAL', local_alert_active:true, red_led_active:true,
      lora_connected:true, firmware_version:'SOFTWARE-TEST-FIXTURE', source:'HARDWARE'}
  })
  expect(response.ok()).toBeTruthy()
  await expect(page.locator('.kpi-value').filter({hasText:'13.4'})).toBeVisible()
  await page.getByRole('link', { name:'Suivi en direct' }).click()
  await expect(page.getByText('Commande LED rouge')).toBeVisible()
  await expect(page.getByText('9.6 cm', { exact:true })).toBeVisible()
  await expect(page.getByRole('heading', { name:'Débit' })).toHaveCount(0)
  await page.goto('/')
  await expect(page.getByText('Service d’itinéraire indisponible')).toBeVisible()
})
