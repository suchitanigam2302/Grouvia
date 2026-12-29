import { words } from './format'

const PACES = ['relaxed', 'moderate', 'packed']

export function buildLookup(catalogue) {
  const { destinations } = catalogue
  const destinationNames = new Map(destinations.map((d) => [d.id, d.name]))
  const activities = new Map()
  for (const destination of destinations) {
    for (const activity of destination.activities) {
      activities.set(activity.id, { ...activity, destination: destination.name })
    }
  }
  const unique = (lists) => [...new Set(lists.flat())].sort()

  return {
    destinationName: (id) => destinationNames.get(id) ?? words(id),
    activityName: (id) => activities.get(id)?.name ?? words(id),
    destinationOfActivity: (id) => activities.get(id)?.destination,
    preferenceName: (preference) =>
      preference.category === 'destination'
        ? (destinationNames.get(preference.value) ?? words(preference.value))
        : words(preference.value),
    // What a member can choose from in each category. "other" is free text.
    options: {
      activity: unique([...activities.values()].map((a) => a.tags)),
      destination: destinations.map((d) => d.id),
      food: unique(destinations.map((d) => d.food_options)),
      pace: PACES,
    },
  }
}
