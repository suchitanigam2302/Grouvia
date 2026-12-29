import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'

import { fakeApi, itinerary, negotiation, openApp, tripRoutes } from './helpers'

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
