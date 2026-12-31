import { expect, test } from '@playwright/test'

const MEMORY = 'The boat ride made me seasick'

/** Registers a member in their own tab. The login belongs to one tab. */
async function register(context, name, wishes) {
  const page = await context.newPage()
  const email = `${name.toLowerCase()}-${Date.now()}@example.com`
  await page.goto('/register')
  await page.getByLabel('Name').fill(name)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill('password-for-tests')
  await page.getByRole('button', { name: 'Create account' }).click()
  await page.getByLabel(/own words/).fill(wishes)
  await page.getByRole('button', { name: 'Find my preferences' }).click()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByText('Is this right?')).toBeHidden()
  return { page, email }
}

async function linkFromEmail(page, address) {
  let link
  await expect(async () => {
    const emails = await (await page.request.get('/api/test/emails')).json()
    link = emails.findLast((e) => e.to === address).text.match(/http\S+/)[0]
  }).toPass()
  return link
}

async function setBudget(page, trip, amount) {
  await page.goto(`${trip}/members`)
  await page.getByLabel('Amount in ₹').fill(amount)
  await page.getByRole('button', { name: 'Save budget' }).click()
  await expect(page.getByRole('button', { name: 'Update budget' })).toBeVisible()
}

const activities = (page) => page.locator('.days .grow').allInnerTexts()

test('a group goes from registration to a trip that everyone approved', async ({ context }) => {
  const errors = []
  context.on('weberror', (error) => errors.push(error.error().message))

  const { page: asha } = await register(context, 'Asha', 'I love nature. I am vegetarian.')
  const { page: ravi, email } = await register(context, 'Ravi', 'I enjoy an old fort')

  await asha.getByLabel('Add a past experience').fill(MEMORY)
  await asha.getByRole('button', { name: 'Remember' }).click()
  await expect(asha.getByText(MEMORY)).toBeVisible()

  await asha.goto('/groups/new')
  await asha.getByLabel('Group name').fill('Friends')
  await asha.getByRole('button', { name: 'Create group' }).click()
  await asha.getByLabel(/by email/).fill(email)
  await asha.getByRole('button', { name: 'Add member' }).click()
  await expect(asha.locator('.row-title', { hasText: 'Ravi' })).toBeVisible()

  await asha.getByRole('link', { name: 'Plan a trip' }).click()
  await asha.getByLabel('Trip name').fill('Winter trip')
  await asha.getByLabel('First day').fill('2027-01-10')
  await asha.getByLabel('Last day').fill('2027-01-13')
  await asha.getByRole('button', { name: 'Create trip' }).click()
  await asha.waitForURL('**/members')
  const trip = new URL(asha.url()).pathname.replace('/members', '')

  await setBudget(asha, trip, '20000')
  await expect(asha.getByText('Waiting for a budget from Ravi.')).toBeVisible()
  await setBudget(ravi, trip, '18000')

  // Asha's page notices Ravi's budget by itself.
  await asha.getByRole('button', { name: 'Start negotiation' }).click()
  await expect(asha.getByText('Agents negotiating')).toBeVisible()
  await expect(asha.getByText('Waiting for approval')).toBeVisible({ timeout: 20_000 })

  await ravi.goto(`${trip}/negotiation`)
  await expect(ravi.getByText('Everyone can agree')).toBeVisible()
  await expect(ravi.locator('body')).not.toContainText('seasick') // memories stay private

  await ravi.goto(`${trip}/itinerary`)
  await expect(ravi.getByRole('heading', { name: /version 1/ })).toBeVisible()
  const first = await activities(ravi)
  expect(first.length).toBeGreaterThan(0)

  await asha.goto(`${trip}/approval`)
  await asha.getByRole('button', { name: 'Approve' }).click()
  await expect(asha.getByText('Waiting for Ravi')).toBeVisible()

  await ravi.goto(`${trip}/approval`)
  await ravi.getByRole('button', { name: 'Ask for changes' }).click()
  await ravi.getByLabel(first[0], { exact: true }).check()
  await ravi.getByRole('button', { name: 'Send changes' }).click()
  await ravi.waitForURL('**/negotiation')
  await expect(ravi.getByText('Waiting for approval')).toBeVisible({ timeout: 20_000 })

  await ravi.goto(`${trip}/itinerary`)
  await expect(ravi.getByRole('heading', { name: /version 2/ })).toBeVisible()
  expect(await activities(ravi)).not.toContain(first[0])

  for (const page of [ravi, asha]) {
    await page.goto(`${trip}/approval`)
    await page.getByRole('button', { name: 'Approve' }).click()
  }
  await expect(asha.getByText('Everyone approved. The trip is final.')).toBeVisible()
  await expect(ravi.getByText('Everyone approved. The trip is final.')).toBeVisible()

  await asha.getByLabel('Your feedback').fill('The last day was too rushed')
  await asha.getByRole('button', { name: 'Continue' }).click()
  await asha.getByRole('button', { name: 'Save memories' }).click()
  // Leaving the page earlier could cancel the request.
  await expect(asha.getByRole('button', { name: 'Save memories' })).toBeHidden()
  await asha.goto('/profile')
  await expect(asha.getByText('The last day was too rushed')).toBeVisible()
  await ravi.goto('/profile')
  await expect(ravi.getByText('No memories yet.')).toBeVisible()

  // Nothing is wider than a small phone.
  await asha.setViewportSize({ width: 360, height: 740 })
  for (const path of [
    '/',
    '/profile',
    ...['members', 'negotiation', 'results', 'itinerary', 'approval'].map(
      (tab) => `${trip}/${tab}`,
    ),
  ]) {
    await asha.goto(path)
    await expect(asha.getByRole('heading', { level: 1 })).toBeVisible()
    const extra = await asha.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    expect(extra, path).toBeLessThanOrEqual(0)
  }
  expect(errors).toEqual([])
})

test('a login ends with log out, and trips of others stay hidden', async ({ context }) => {
  const { page } = await register(context, 'Meera', 'I love nature')
  await page.goto('/trips/999999')
  await expect(page.getByRole('alert')).toHaveText('Trip not found')

  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible()
  await page.goto('/profile')
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible()
})

test('a forgotten password is replaced with the link from the email', async ({ context }) => {
  const { page, email } = await register(context, 'Kabir', 'I love nature')
  await page.getByRole('button', { name: 'Log out' }).click()
  await page.getByRole('link', { name: 'Forgot password?' }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByRole('button', { name: 'Send link' }).click()
  await expect(page.getByText(/a link is on its way/)).toBeVisible()

  await page.goto(await linkFromEmail(page, email))
  await page.getByLabel(/^Password/).fill('a-new-password')
  await page.getByRole('button', { name: 'Save password' }).click()
  await expect(page.getByText(/new password is saved/)).toBeVisible()

  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill('a-new-password')
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page.getByRole('heading', { name: 'Your trips' })).toBeVisible()
})

test('Google login creates an account', async ({ page }) => {
  // Stands in for Google's script. The server checks the signed token as it does in real life.
  await page.route('https://accounts.google.com/gsi/client', (route) =>
    route.fulfill({
      contentType: 'text/javascript',
      body: `window.google = { accounts: { id: {
        initialize(options) { this.options = options },
        renderButton(place) {
          const button = document.createElement('button')
          button.textContent = 'Continue with Google'
          button.onclick = async () => {
            const answer = await fetch('/api/test/google-token?email=nila@gmail.com')
            this.options.callback({ credential: await answer.json() })
          }
          place.append(button)
        },
      } } }`,
    }),
  )
  await page.goto('/login')
  await page.getByRole('button', { name: 'Continue with Google' }).click()
  await expect(page.getByRole('heading', { name: 'Your trips' })).toBeVisible()
})

test('a friend without an account joins through the invitation email', async ({ context }) => {
  const { page: asha } = await register(context, 'Asha', 'I love nature')
  await asha.goto('/groups/new')
  await asha.getByLabel('Group name').fill('Goa friends')
  await asha.getByRole('button', { name: 'Create group' }).click()
  const address = `zoya-${Date.now()}@example.com`
  await asha.getByLabel(/by email/).fill(address)
  await asha.getByRole('button', { name: 'Add member' }).click()
  await expect(asha.getByText(/we sent an invitation/)).toBeVisible()
  await expect(asha.getByText('Invited', { exact: true })).toBeVisible()

  const zoya = await context.newPage()
  await zoya.goto(await linkFromEmail(zoya, address))
  await expect(zoya.getByText('Goa friends')).toBeVisible()
  await zoya.getByRole('link', { name: 'Create an account' }).click()
  await expect(zoya.getByLabel('Email')).toHaveValue(address)
  await zoya.getByLabel('Name').fill('Zoya')
  await zoya.getByLabel(/^Password/).fill('password-for-tests')
  await zoya.getByRole('button', { name: 'Create account' }).click()
  await zoya.getByRole('button', { name: 'Join as Zoya' }).click()
  await expect(zoya.getByRole('heading', { name: 'Goa friends' })).toBeVisible()

  await asha.reload()
  await expect(asha.locator('.row-title', { hasText: 'Zoya' })).toBeVisible()
  await expect(asha.getByText('Invited', { exact: true })).toBeHidden()
})

test('a trip can change, and members can leave', async ({ context }) => {
  const { page: asha } = await register(context, 'Asha', 'I love nature')
  const { page: ravi, email } = await register(context, 'Ravi', 'I enjoy an old fort')
  asha.on('dialog', (dialog) => dialog.accept())
  await asha.goto('/groups/new')
  await asha.getByLabel('Group name').fill('Hikers')
  await asha.getByRole('button', { name: 'Create group' }).click()
  await asha.getByLabel(/by email/).fill(email)
  await asha.getByRole('button', { name: 'Add member' }).click()
  await expect(asha.getByRole('button', { name: 'Remove Ravi' })).toBeVisible()
  const group = asha.url()

  await asha.getByRole('link', { name: 'Plan a trip' }).click()
  await asha.getByLabel('Trip name').fill('Short trip')
  await asha.getByLabel('First day').fill('2027-01-10')
  await asha.getByLabel('Last day').fill('2027-01-11')
  await asha.getByRole('button', { name: 'Create trip' }).click()
  await asha.waitForURL('**/members')
  const trip = new URL(asha.url()).pathname.replace('/members', '')
  await setBudget(asha, trip, '20000')
  await expect(asha.getByText('Waiting for a budget from Ravi.')).toBeVisible()

  await asha.getByRole('button', { name: 'Change name, dates or budget' }).click()
  await asha.getByLabel('Trip name').fill('Long trip')
  await asha.getByLabel('Last day').fill('2027-01-13')
  await asha.getByRole('button', { name: 'Save changes' }).click()
  await expect(asha.getByRole('heading', { name: 'Long trip' })).toBeVisible()

  await asha.goto(group)
  await asha.getByRole('button', { name: 'Remove Ravi' }).click()
  await expect(asha.getByRole('button', { name: 'Remove Ravi' })).toBeHidden()
  await ravi.goto(trip)
  await expect(ravi.getByRole('alert')).toHaveText('Trip not found')

  await asha.goto(trip)
  await expect(asha.getByRole('button', { name: 'Start negotiation' })).toBeEnabled()
  await asha.getByRole('button', { name: 'Delete trip' }).click()
  await expect(asha.getByText('No trips yet.')).toBeVisible()
})
