import { useCatalogue } from '../context/CatalogueContext'
import { money } from '../lib/format'
import { ScoreBars } from './ScoreBars'

export function PlanCard({ plan, nameOf, children }) {
  const { destinationName, activityName } = useCatalogue()
  return (
    <article className="plan">
      <header>
        <h3>{destinationName(plan.destination_id)}</h3>
        <p className="big-score">
          {Math.round(plan.group_score)}
          <span className="muted"> group score</span>
        </p>
      </header>
      <p>{plan.activity_ids.map(activityName).join(', ')}</p>
      {plan.compromise && <p className="muted">{plan.compromise}</p>}
      <ScoreBars
        scores={plan.member_scores.map((s) => ({
          id: s.user_id,
          name: nameOf(s.user_id),
          score: s.satisfaction,
        }))}
      />
      <p className="muted">
        About {money(plan.cost_per_person)} per person. Fairness {Math.round(plan.fairness * 100)}%.
      </p>
      {children}
    </article>
  )
}
