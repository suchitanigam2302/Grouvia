import { expect, test } from 'vitest'

import { dateOfDay, listNames, money, tripDays } from './format'

test('money uses Indian grouping', () => {
  expect(money('150000.00')).toBe('₹1,50,000')
})

test('days are counted across a month end', () => {
  expect(tripDays({ start_date: '2027-01-30', end_date: '2027-02-02' })).toBe(4)
  expect(dateOfDay('2027-01-30', 3)).toContain('1 Feb')
})

test('names are joined like a sentence', () => {
  expect(listNames(['Asha', 'Ravi', 'Meera'])).toBe('Asha, Ravi, and Meera')
})
