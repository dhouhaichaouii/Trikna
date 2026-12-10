import { test, expect } from '@playwright/test'

test.beforeEach(async ({page}) => {
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
})

test('citizen flood map, report and mobile RTL',async({page})=>{
  const itineraryRequests: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/api/v1/routes/')) itineraryRequests.push(request.url())
  })
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Surveillance des crues'})).toBeVisible()
  await expect(page.getByText('Passage simulé',{exact:true}).first()).toBeVisible()
  await expect(page.getByRole('button',{name:'Vérifier mon trajet'})).toHaveCount(0)
  await page.screenshot({path:'test-results/public-desktop.png',fullPage:true})
  await page.getByRole('link',{name:'Carte des crues'}).last().click()
  await expect(page.getByRole('heading',{name:'Carte des crues'})).toBeVisible()
  await expect(page.locator('.leaflet-interactive.leaflet-marker-icon, .leaflet-overlay-pane circle, .leaflet-overlay-pane path').nth(1)).toBeVisible()
  await page.getByRole('link',{name:'Signaler'}).click()
  await page.getByLabel('Lieu',{exact:true}).fill('C35 Mornag')
  await page.getByLabel('Description',{exact:true}).fill('Water visible on the road shoulder.')
  await page.screenshot({path:'test-results/report-desktop.png',fullPage:true})
  await page.getByRole('button',{name:'Envoyer le signalement'}).click()
  await expect(page.getByRole('status')).toContainText('Signalement reçu')
  await page.setViewportSize({width:390,height:844})
  await page.getByRole('button',{name:'عربي'}).click()
  await expect(page.locator('html')).toHaveAttribute('dir','rtl')
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  await page.screenshot({path:'test-results/citizen-mobile-rtl.png',fullPage:true})
  expect(itineraryRequests).toEqual([])
})

test('expert navigation and live WebSocket update',async({page,request})=>{
  await page.goto('/expert')
  await page.getByLabel('Identifiant').fill('expert')
  await page.getByLabel('Mot de passe').fill('trikna-demo')
  await page.getByRole('button',{name:'Se connecter'}).click()
  await expect(page.getByRole('heading',{name:'Vue d’ensemble'})).toBeVisible()
  await expect(page.getByText('En direct',{exact:false}).first()).toBeVisible()
  await expect(page.getByText('Sites surveillés')).toBeVisible()
  await page.screenshot({path:'test-results/expert-desktop.png',fullPage:true})
  const controls = await request.post('/api/v1/auth/login',{data:{username:'expert',password:'trikna-demo'}})
  const token = (await controls.json()).access_token
  const headers = {Authorization:'Bearer '+token}
  await request.post('/api/v1/simulation/pause',{headers})
  try {
    const response = await request.post('/api/v1/telemetry',{headers:{'X-Device-Key':'local-demo-simulator-key'},data:{
      message_id:crypto.randomUUID(),station_id:'TRIKNA-001',timestamp:new Date().toISOString(),
      water_level_cm:26.4,sensor_valid:true,lora_connected:true,source:'SIMULATED',firmware_version:'e2e'
    }})
    expect(response.ok()).toBeTruthy()
    await expect(page.locator('.kpi-value').filter({hasText:'26.4'})).toBeVisible()
    await page.getByRole('link',{name:'Suivi en direct'}).click()
    await expect(page.getByRole('heading',{name:'Niveau en direct'})).toBeVisible()
    await page.getByRole('link',{name:'Prévisions IA'}).click()
    await page.getByRole('button',{name:'Générer une prévision'}).click()
    await expect(page.getByText(/MOCK · demo-trend/)).toBeVisible()
    await page.getByRole('link',{name:'Laboratoire de simulation'}).click()
    await expect(page.getByRole('heading',{name:'Station ESP32 virtuelle'})).toBeVisible()
    const expertPages = [
      ['Carte des crues','État des passages'],
      ['Alertes et événements','Signalements citoyens'],
      ['État des appareils','Historique de maintenance'],
      ['Données historiques','Télémétrie enregistrée'],
      ['Rapports','Rapport de station'],
      ['Paramètres','Préférences du tableau de bord']
    ]
    for (const [link,heading] of expertPages) {
      await page.getByRole('link',{name:link,exact:true}).click()
      await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
    }
    await page.setViewportSize({width:390,height:844})
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  } finally {
    await request.post('/api/v1/simulation/start',{headers})
  }
})
