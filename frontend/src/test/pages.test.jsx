import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import { fakeApi, itinerary, negotiation, openApp, tripRoutes } from './helpers'
import { ErrorBoundary } from '../components/ErrorBoundary'

test('visitors must log in, and return to the page they wanted', async () => {
  const sent = fakeApi({
    'POST /auth/login': { access_token: 'new' },
    'GET /me/preferences': [],
    'GET /me/memories': [],
  })
  openApp('/profile', { loggedIn: false })
  await userEvent.type(screen.getByLabelText('Email'), 'asha@example.com')
  await userEvent.type(screen.getByLabelText('Password'), 'long-password')
  await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
  expect(await screen.findByRole('heading', { name: 'My profile' })).toBeInTheDocument()
  expect(sent[0].data.get('username')).toBe('asha@example.com')
})

test('a wrong password shows the reason', async () => {
  fakeApi({
    'POST /auth/login': () => Response.json({ detail: 'Wrong email or password' }, { status: 401 }),
  })
  openApp('/login', { loggedIn: false })
  await userEvent.type(screen.getByLabelText('Email'), 'asha@example.com')
  await userEvent.type(screen.getByLabelText('Password'), 'wrong')
  await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password')
})

test('AI preferences are saved only after the member confirms them', async () => {
  const draft = {
    category: 'activity',
    value: 'beach',
    sentiment: 'like',
    weight: 3,
    is_hard: false,
  }
  const sent = fakeApi({
    'GET /me/preferences': [],
    'GET /me/memories': [],
    'POST /me/preferences/analyze': [draft],
    'PUT /me/preferences': [],
  })
  openApp('/profile')
  await userEvent.type(await screen.findByLabelText(/own words/), 'I love beaches')
  await userEvent.click(screen.getByRole('button', { name: 'Find my preferences' }))
  await userEvent.selectOptions(await screen.findByLabelText('Importance of beach'), 'Very high')
  expect(sent.map((s) => s.key)).toEqual(['POST /me/preferences/analyze'])

  await userEvent.click(screen.getByRole('button', { name: 'Save preferences' }))
  await waitFor(() =>
    expect(sent.at(-1)).toEqual({ key: 'PUT /me/preferences', data: [{ ...draft, weight: 5 }] }),
  )
})

test('the negotiation shows conflicts, proposals and agents that are still busy', async () => {
  fakeApi(tripRoutes(negotiation('negotiating', 'in_progress')))
  openApp('/trips/7/negotiation')
  expect(await screen.findByText('Each agent is reviewing the plan…')).toBeInTheDocument()
  expect(screen.getByText('beach:').parentElement).toHaveTextContent('Asha for, Ravi against')
  expect(screen.getByText('Objects to Boat cruise')).toBeInTheDocument()
  expect(screen.getByText('Reviewing…')).toBeInTheDocument() // Ravi's agent
})

test('without agreement the group chooses a plan', async () => {
  const sent = fakeApi({
    ...tripRoutes(negotiation('planning', 'no_consensus')),
    'POST /trips/7/alternatives/0': itinerary,
  })
  openApp('/trips/7/results')
  const button = await screen.findByRole('button', { name: 'Choose this plan' })
  expect(screen.getByText('Ravi').closest('li')).toHaveClass('low')
  await userEvent.click(button)
  await waitFor(() => expect(sent[0].key).toBe('POST /trips/7/alternatives/0'))
})

test('an agreed plan offers nothing to choose', async () => {
  fakeApi(tripRoutes(negotiation('awaiting_approval', 'consensus')))
  openApp('/trips/7/results')
  expect(await screen.findByText('The agents agreed on a plan')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Choose this plan' })).not.toBeInTheDocument()
})

test('the itinerary lists every day and splits the cost', async () => {
  fakeApi(tripRoutes(negotiation('awaiting_approval', 'consensus')))
  openApp('/trips/7/itinerary')
  const secondDay = (await screen.findByText(/Day 2/)).closest('li')
  expect(within(secondDay).getByText('Free day')).toBeInTheDocument()
  expect(screen.getByText('₹7,800')).toBeInTheDocument() // 9,000 minus 1,200 for activities
})

test('asking for changes names the version and the rejected activity', async () => {
  const sent = fakeApi({
    ...tripRoutes(negotiation('awaiting_approval', 'consensus')),
    'POST /trips/7/itinerary/decision': { outcome: 'waiting', negotiation_started: false },
  })
  openApp('/trips/7/approval')
  await userEvent.click(await screen.findByRole('button', { name: 'Ask for changes' }))
  expect(screen.getByRole('button', { name: 'Send changes' })).toBeDisabled()
  await userEvent.click(screen.getByLabelText('Boat cruise'))
  await userEvent.click(screen.getByRole('button', { name: 'Send changes' }))
  await waitFor(() =>
    expect(sent[0]?.data).toEqual({
      version_id: 21,
      approved: false,
      feedback: null,
      rejected_activities: ['goa-boat'],
    }),
  )
})

test('negotiation cannot start while a budget is missing', async () => {
  const routes = tripRoutes({ trip_status: 'planning', run_number: null, rounds: [] })
  routes['GET /trips/7/members'][1].has_budget = false
  fakeApi({
    ...routes,
    'GET /trips/7/budget': () => Response.json(null),
    'GET /me/preferences?trip_id=7': [],
  })
  openApp('/trips/7')
  expect(await screen.findByText('Waiting for a budget from Ravi.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Start negotiation' })).toBeDisabled()
})

const OPTIONS = { 'GET /auth/options': { google_client_id: 'test-client', password_reset: true } }

/** Replaces Google's script, which the page would load from the internet. */
function fakeGoogle() {
  let options
  vi.stubGlobal('google', {
    accounts: { id: { initialize: (value) => (options = value), renderButton: () => {} } },
  })
  vi.spyOn(document.head, 'append').mockImplementation((script) => script.onload())
  return {
    choose: async () => {
      await waitFor(() => expect(options).toBeDefined())
      await act(async () => options.callback({ credential: 'google-token' }))
    },
  }
}

test('Google asks once for the password of an account that already has one', async () => {
  const google = fakeGoogle()
  const sent = fakeApi({
    ...OPTIONS,
    'POST /auth/google': ({ password }) =>
      password
        ? { access_token: 'token' }
        : Response.json({ detail: 'Enter its password once' }, { status: 409 }),
    'GET /groups': [],
    'GET /me/preferences': [],
  })
  openApp('/login', { loggedIn: false })
  await google.choose()
  await userEvent.type(await screen.findByLabelText('Password of your account'), 'long-password')
  await userEvent.click(screen.getByRole('button', { name: 'Connect Google' }))

  expect(await screen.findByRole('heading', { name: 'Your trips' })).toBeVisible()
  expect(sent.at(-1).data).toEqual({ credential: 'google-token', password: 'long-password' })
})

test('the login page hides what the server is not set up for', async () => {
  fakeApi({ 'GET /auth/options': { google_client_id: null, password_reset: false } })
  openApp('/login', { loggedIn: false })
  await waitFor(() => expect(fetch).toHaveBeenCalled())

  expect(screen.queryByText('Forgot password?')).toBeNull()
  expect(screen.queryByText('or')).toBeNull()
})

test('a new password is saved with the secret from the link', async () => {
  const sent = fakeApi({ 'POST /auth/reset-password': new Response(null, { status: 204 }) })
  openApp('/reset-password#secret', { loggedIn: false })
  await userEvent.type(screen.getByLabelText(/^Password/), 'long-password')
  await userEvent.click(screen.getByRole('button', { name: 'Save password' }))

  expect(await screen.findByText(/new password is saved/)).toBeVisible()
  expect(sent).toEqual([
    { key: 'POST /auth/reset-password', data: { token: 'secret', password: 'long-password' } },
  ])
})

test('after new dates the old plan is not offered any more', async () => {
  fakeApi(tripRoutes(negotiation('planning', 'consensus')))
  openApp('/trips/7/results')
  expect(await screen.findByText('The trip has changed')).toBeInTheDocument()
  expect(screen.queryByText('Open the itinerary')).toBeNull()
  expect(document.title).toBe('Winter trip | Grouvia')
})

test('the owner removes a member only after confirming', async () => {
  const sent = fakeApi({
    'GET /groups': [{ id: 3, name: 'Friends' }],
    'GET /groups/3/members': [
      { user_id: 1, name: 'Asha', role: 'owner' },
      { user_id: 2, name: 'Ravi', role: 'member' },
    ],
    'GET /groups/3/trips': [],
    'GET /groups/3/shared-memories': [],
    'GET /groups/3/invitations': [],
    'DELETE /groups/3/members/2': new Response(null, { status: 204 }),
  })
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true)
  vi.stubGlobal('confirm', confirm)
  openApp('/groups/3')
  const button = await screen.findByRole('button', { name: 'Remove Ravi' })
  await userEvent.click(button)
  expect(sent).toEqual([])
  await userEvent.click(button)
  await waitFor(() => expect(sent[0]?.key).toBe('DELETE /groups/3/members/2'))
})

test('a crash shows a message instead of a white page', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  const Broken = () => {
    throw new Error('bug')
  }
  render(
    <ErrorBoundary>
      <Broken />
    </ErrorBoundary>,
  )
  expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong')
})
