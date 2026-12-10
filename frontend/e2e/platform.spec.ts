import { test, expect } from '@playwright/test'

test('official icon loads in citizen, login and expert layouts at all viewport sizes', async ({page, request}) => {
  await page.goto('/')
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href','/trikna-icon.png')
  const icon = await request.get('/trikna-icon.png')
  expect(icon.ok()).toBeTruthy()
  expect(icon.headers()['content-type']).toContain('image/png')

  for (const [path, brand] of [['/', '.public-brand'], ['/expert/login', '.login-brand'], ['/expert', '.side-logo']]) {
    await page.goto(path)
    if (path === '/expert') {
      await page.getByLabel('Identifiant').fill('expert')
      await page.getByLabel('Mot de passe').fill('trikna-demo')
      await page.getByRole('button',{name:'Se connecter'}).click()
    }
    const link = page.locator(brand)
    const image = link.locator('img')
    await expect(link).toHaveAccessibleName('TRIKNA')
    await expect(image).toHaveJSProperty('naturalWidth',1254)
    await expect(image).toHaveJSProperty('naturalHeight',1254)
    for (const width of [1440, 768, 390]) {
      await page.setViewportSize({width,height:900})
      await expect(image).toBeVisible()
      await expect.poll(async () => {
        const box = await image.boundingBox()
        return box != null && box.width > 0 && box.height === box.width && box.x + box.width <= width
      }).toBe(true)
    }
  }
})

test('citizen home, report and mobile RTL',async({page})=>{
  const itineraryRequests: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/api/v1/routes/')) itineraryRequests.push(request.url())
  })
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Surveillance des crues'})).toBeVisible()
  await expect(page.getByText('Passage simulé',{exact:true}).first()).toBeVisible()
  await expect(page.getByRole('button',{name:'Vérifier mon trajet'})).toHaveCount(0)
  await page.screenshot({path:'test-results/public-desktop.png',fullPage:true})
  await expect(page.locator('a[href="/map"]')).toHaveCount(0)
  await page.goto('/map')
  await expect(page).toHaveURL(/\/$/)
  await page.getByRole('link',{name:'Signaler',exact:true}).click()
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
  await expect(page.locator('a[href="/expert/map"]')).toHaveCount(0)
  await expect(page.getByRole('heading',{name:'Carte des crues'})).toHaveCount(0)
  await page.goto('/expert/map')
  await expect(page).toHaveURL(/\/expert\/?$/)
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
    const waterCard = page.locator('section.card').filter({has:page.getByRole('heading',{name:'Suivi du niveau d’eau'})})
    const alertsCard = page.locator('section.card').filter({has:page.getByRole('heading',{name:'Alertes et événements récents'})})
    await expect(waterCard.locator('.recharts-responsive-container')).toHaveCSS('height','375px')
    expect((await waterCard.boundingBox())?.width).toBe((await alertsCard.boundingBox())?.width)
    await page.getByRole('link',{name:'Suivi en direct'}).click()
    await expect(page.getByRole('heading',{name:'Niveau en direct'})).toBeVisible()
    await page.getByRole('link',{name:'Prévisions IA'}).click()
    await page.getByRole('button',{name:'Générer une prévision'}).click()
    await expect(page.getByText(/MOCK · demo-trend/)).toBeVisible()
    await page.getByRole('link',{name:'Laboratoire de simulation'}).click()
    await expect(page.getByRole('heading',{name:'Station ESP32 virtuelle'})).toBeVisible()
    const expertPages = [
      ['Alertes et événements','Signalements citoyens'],
      ['État des appareils','Historique de maintenance'],
      ['Données historiques','Télémétrie enregistrée'],
      ['Rapports','Rapport de station'],
      ['Paramètres','Préférences du tableau de bord']
    ]
    for (const [link,heading] of expertPages) {
      await page.getByRole('link',{name:link,exact:true}).click()
      await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
      if (link === 'Alertes et événements') {
        await expect(page.getByRole('combobox',{name:'État du signalement'}).first()).toBeVisible()
        const location = 'Signalement direct '+crypto.randomUUID()
        const report = await request.post('/api/v1/citizen-reports',{multipart:{
          category:'ford', location, description:'Signalement reçu pendant la consultation Expert.'
        }})
        expect(report.status()).toBe(201)
        await expect(page.getByText(location,{exact:false})).toBeVisible({timeout:9000})
      }
    }
    await page.setViewportSize({width:390,height:844})
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  } finally {
    await request.post('/api/v1/simulation/start',{headers})
  }
})
