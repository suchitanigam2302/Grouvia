import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'

import App from '../App'
import { tokenStore } from '../api/client'
import { AuthProvider } from '../context/AuthContext'

const activity = (id, name, tags) => ({ id, name, tags, cost: '0', duration_hours: 3 })
export const catalogue = {
  destinations: [
    {
      id: 'goa',
      name: 'Goa',
      food_options: ['vegetarian'],
      activities: [
        activity('goa-beach', 'Palolem Beach', ['beach']),
        activity('goa-boat', 'Boat cruise', ['water_sports']),
      ],
    },
  ],
}

/**
 * Replaces fetch. `routes` maps "GET /path" to an answer, or to a function of the request body.
 * Returns the list of requests that changed something.
 */
export function fakeApi(routes) {
  const sent = []
  const all = {
    'GET /auth/me': { id: 1, name: 'Asha', email: 'asha@example.com' },
    'GET /catalogue': catalogue,
    ...routes,
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, { method, body }) => {
      const key = `${method} ${url.replace(/^\/api/, '')}`
      const data = typeof body === 'string' ? JSON.parse(body) : body
      if (method !== 'GET') sent.push({ key, data })
      if (!(key in all)) return Response.json({ detail: `No fake for ${key}` }, { status: 404 })
      const answer = typeof all[key] === 'function' ? all[key](data) : all[key]
      return answer instanceof Response ? answer : Response.json(answer)
    }),
  )
  return sent
}

export function openApp(path, { loggedIn = true } = {}) {
  if (loggedIn) tokenStore.set('token')
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  )
}

const review = { round_number: 1, objections: [], requests: [], gives_up: [], problem: null }
const plan = {
  destination_id: 'goa',
  activity_ids: ['goa-beach'],
  compromise: 'Beach for everyone.',
  cost_per_person: '9000',
  member_scores: [
    { user_id: 1, satisfaction: 90, parts: {} },
    { user_id: 2, satisfaction: 40, parts: {} },
  ],
  group_score: 55,
  fairness: 0.87,
  selection_score: 55,
}

export function negotiation(status, roundStatus) {
  return {
    trip_status: status,
    run_number: 1,
    rounds: [
      {
        round_number: 1,
        status: roundStatus,
        group_score: 55,
        conflicts: [{ category: 'activity', value: 'beach', wanted_by: [1], unwanted_by: [2] }],
        plans: [plan],
        blockers: [],
        problem: null,
        agents: [
          {
            user_id: 1,
            proposal: {
              user_id: 1,
              choices: [
                {
                  destination_id: 'goa',
                  activities: [{ activity_id: 'goa-beach', flexible: true }],
                },
              ],
              problem: null,
            },
            review: { ...review, user_id: 1, objections: ['goa-boat'] },
          },
        ],
      },
    ],
  }
}

export function tripRoutes(progress) {
  const member = (user_id, name) => ({
    user_id,
    name,
    role: user_id === 1 ? 'owner' : 'member',
    has_budget: true,
    preferences: [],
    check_yourself: [],
  })
  return {
    'GET /trips/7': {
      id: 7,
      group_id: 3,
      title: 'Winter trip',
      start_date: '2027-01-10',
      end_date: '2027-01-12',
      group_budget: null,
      status: progress.trip_status,
    },
    'GET /trips/7/members': [member(1, 'Asha'), member(2, 'Ravi')],
    'GET /trips/7/negotiation': progress,
    'GET /trips/7/itinerary': itinerary,
  }
}

const approval = (user_id, satisfaction_score) => ({
  user_id,
  satisfaction_score,
  status: 'pending',
  feedback: null,
  rejected_activities: [],
})
export const itinerary = {
  version_id: 21,
  version_number: 1,
  status: 'proposed',
  group_score: 70,
  total_cost: '18000',
  items: [
    {
      day_number: 1,
      start_time: '09:00:00',
      end_time: '12:00:00',
      activity_id: 'goa-beach',
      estimated_cost: '0',
    },
    {
      day_number: 3,
      start_time: '15:00:00',
      end_time: '18:00:00',
      activity_id: 'goa-boat',
      estimated_cost: '1200',
    },
  ],
  approvals: [approval(1, 90), approval(2, 60)],
}
