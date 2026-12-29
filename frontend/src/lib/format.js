const rupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})
const day = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
})
const DAY_MS = 24 * 60 * 60 * 1000

export const money = (amount) => rupees.format(Number(amount))
export const words = (value) => value.replaceAll('_', ' ')
export const clock = (time) => time.slice(0, 5)

// "2027-01-10" is read as midnight UTC, so it must also be shown in UTC. Otherwise people west
// of London would see the day before.
export const formatDate = (iso) => day.format(new Date(iso))
export const dateOfDay = (startDate, dayNumber) =>
  day.format(new Date(new Date(startDate).getTime() + (dayNumber - 1) * DAY_MS))
export const tripDays = (trip) =>
  Math.round((new Date(trip.end_date) - new Date(trip.start_date)) / DAY_MS) + 1

export function listNames(names) {
  return new Intl.ListFormat('en', { type: 'conjunction' }).format(names)
}

export const TRIP_STATUS = {
  planning: 'Planning',
  negotiating: 'Agents negotiating',
  awaiting_approval: 'Waiting for approval',
  finalized: 'Finalized',
  failed: 'Needs another try',
}
