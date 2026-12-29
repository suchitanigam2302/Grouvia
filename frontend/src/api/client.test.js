import { expect, test, vi } from 'vitest'

import { SESSION_EXPIRED, api, errorMessage, tokenStore } from './client'

const answer = (body, status) =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Response.json(body, { status })),
  )

test('sends the login token with every request', async () => {
  tokenStore.set('abc')
  answer([], 200)
  await api.get('/groups')
  expect(fetch).toHaveBeenCalledWith(
    '/api/groups',
    expect.objectContaining({ headers: { Authorization: 'Bearer abc' } }),
  )
})

test('an expired login is forgotten and announced', async () => {
  tokenStore.set('old')
  answer({ detail: 'Please log in again' }, 401)
  const announced = vi.fn()
  window.addEventListener(SESSION_EXPIRED, announced, { once: true })
  await expect(api.get('/groups')).rejects.toThrow('Please log in again')
  expect(tokenStore.get()).toBeNull()
  expect(announced).toHaveBeenCalled()
})

test('a network failure gives a readable message', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
  await expect(api.get('/groups')).rejects.toThrow('Cannot reach the server')
})

test('204 has no data', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(null, { status: 204 })),
  )
  expect(await api.delete('/me/memories/1')).toBeNull()
})

test('validation errors name the field', () => {
  const detail = [
    { loc: ['body', 'group_budget'], msg: 'Input should be greater than 0' },
    { loc: ['body'], msg: 'Value error, The trip cannot end before it starts' },
  ]
  expect(errorMessage({ detail }, 422)).toBe(
    'group budget: Input should be greater than 0. The trip cannot end before it starts',
  )
})
