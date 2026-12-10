import { expect, test } from '@playwright/test'

test('public demo serves the SPA, real classifier on simulation, scenarios and shared reports', async ({page, request}) => {
  test.skip(process.env.TRIKNA_RENDER_E2E !== '1', 'Requires a disposable public demo')
  test.setTimeout(90000)
  expect(await (await request.get('/api/v1/health')).json()).toMatchObject({
    source:'SIMULATED', public_demo:true, simulation_enabled:true
  })
  await page.goto('/')
  await expect(page.getByText('Passage simulé',{exact:true}).first()).toBeVisible()
  await page.goto('/expert/predictions')
  await expect(page.getByText(/jury-demo \/ Try-Trikna-2026/)).toBeVisible()
  await page.getByLabel('Identifiant').fill('jury-demo')
  await page.getByLabel('Mot de passe').fill('Try-Trikna-2026')
  await page.getByRole('button',{name:'Se connecter'}).click()
  await page.getByRole('link',{name:'Prévisions IA'}).click()
  await expect(page.getByText('Inférence XGBoost sur télémétrie simulée')).toBeVisible()
  await expect(page.getByText('Modèle disponible',{exact:true})).toBeVisible()
  await expect(page.getByText('Score de risque actuel',{exact:true}).locator('..')).toContainText('%',{timeout:55000})
  await page.getByRole('link',{name:'Laboratoire de simulation'}).click()
  await page.getByLabel('Scénario').selectOption('critical')
  await expect(page.getByLabel('Scénario')).toHaveValue('critical')
  const login = await request.post('/api/v1/auth/login',{data:{username:'jury-demo',password:'Try-Trikna-2026'}})
  const headers = {Authorization:'Bearer '+(await login.json()).access_token}
  expect((await request.patch('/api/v1/stations/TRIKNA-001/settings',{headers,data:{warning:4,critical:5}})).status()).toBe(403)
  expect((await request.post('/api/v1/telemetry',{data:{}})).status()).toBe(401)
  expect((await request.post('/api/v1/citizen-reports',{multipart:{
    category:'ford',location:'Demo oversize',description:'Oversize upload check',
    photo:{name:'large.png',mimeType:'image/png',buffer:Buffer.alloc(2*1024*1024)}
  }})).status()).toBe(413)
  const report = await request.post('/api/v1/citizen-reports',{multipart:{
    category:'ford',location:'Render isolated smoke test',description:'Synthetic report for the disposable deployment.'
  }})
  expect(report.status()).toBe(201)
  const id = (await report.json()).id
  await page.getByRole('link',{name:'Alertes et événements'}).click()
  const row = page.getByText(/Render isolated smoke test/).locator('../..')
  await expect(row).toBeVisible()
  await row.getByRole('combobox').selectOption('verified')
  await expect.poll(async () => {
    const response = await request.get('/api/v1/citizen-reports',{headers})
    const data = await response.json()
    return data.find((item: {id: number})=>item.id===id)?.status
  }).toBe('verified')
  await page.getByRole('button',{name:'EN',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Citizen reports'})).toBeVisible()
  await page.getByRole('button',{name:'عربي',exact:true}).click()
  await expect(page.locator('html')).toHaveAttribute('dir','rtl')
})
