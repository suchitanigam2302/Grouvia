import { useCatalogue } from '../context/CatalogueContext'

export function PreferenceChips({ preferences }) {
  const { preferenceName } = useCatalogue()
  return (
    <ul className="chips">
      {preferences.map((p) => (
        <li key={`${p.category}-${p.value}`} className={`chip ${p.sentiment}`}>
          {p.sentiment === 'dislike' && 'Avoid: '}
          {preferenceName(p)}
          {p.is_hard && <strong> (must)</strong>}
        </li>
      ))}
    </ul>
  )
}
