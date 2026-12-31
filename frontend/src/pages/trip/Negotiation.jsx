import { Link } from 'react-router-dom'

import { Avatar } from '../../components/Avatar'
import { Empty, Loading } from '../../components/Feedback'
import { ScoreBars } from '../../components/ScoreBars'
import { useCatalogue } from '../../context/CatalogueContext'
import { listNames, money } from '../../lib/format'
import { useTrip } from './TripLayout'

const ROUND_STATUS = {
  in_progress: 'In progress',
  consensus: 'Everyone can agree',
  no_consensus: 'No agreement yet',
  failed: 'Stopped',
}

export function Negotiation() {
  const { status, negotiation } = useTrip()
  const { rounds } = negotiation
  if (rounds.length === 0) {
    return status === 'negotiating' ? (
      <Loading>The agents are getting ready…</Loading>
    ) : (
      <Empty title="The agents have not started">
        <p>
          When every member has a budget, start on the <Link to="../members">Members</Link> tab.
        </p>
      </Empty>
    )
  }
  return (
    <>
      <p className="live" role="status">
        {status === 'negotiating' ? <strong>{currentStep(rounds.at(-1))}</strong> : null}
        {(status === 'awaiting_approval' || status === 'finalized') && (
          <Link to="../itinerary" className="button">
            Open the itinerary
          </Link>
        )}
        {status === 'planning' &&
          (rounds.at(-1).status === 'consensus' ? (
            <>
              The trip has changed since this negotiation.{' '}
              <Link to="../members">Negotiate again</Link>
            </>
          ) : (
            <Link to="../results" className="button">
              Choose one of the plans
            </Link>
          ))}
        {status === 'failed' && (
          <Link to="../results" className="button">
            See what went wrong
          </Link>
        )}
      </p>
      <ol className="rounds">
        {rounds.map((round) => (
          <Round key={round.round_number} round={round} />
        ))}
      </ol>
    </>
  )
}

/** Explains what is happening from the messages saved so far. */
function currentStep(round) {
  if (round.status === 'consensus') return 'Agreed. Writing the day-by-day itinerary…'
  if (round.status === 'no_consensus') return 'Working on the next step…'
  if (round.plans.length > 0) return 'Each agent is reviewing the plan…'
  if (round.agents.some((a) => a.proposal)) return 'Looking for plans that suit everyone…'
  return 'Each agent is choosing for its member…'
}

function Round({ round }) {
  const { nameOf, members } = useTrip()
  const { destinationName, activityName, preferenceName } = useCatalogue()
  const [plan] = round.plans
  // Members whose agent has not answered yet are listed too.
  const agents = members.map(
    (m) => round.agents.find((a) => a.user_id === m.user_id) ?? { user_id: m.user_id },
  )

  return (
    <li className="round">
      <header>
        <h2>Round {round.round_number}</h2>
        <span className={`badge ${round.status}`}>{ROUND_STATUS[round.status]}</span>
      </header>

      {round.round_number === 1 && round.conflicts.length > 0 && (
        <>
          <h3>Conflicts</h3>
          <ul className="conflicts">
            {round.conflicts.map((c) => (
              <li key={`${c.category}-${c.value}`}>
                <strong>{preferenceName(c)}:</strong> {listNames(c.wanted_by.map(nameOf))} for,{' '}
                {listNames(c.unwanted_by.map(nameOf))} against
              </li>
            ))}
          </ul>
        </>
      )}

      {round.round_number === 1 && (
        <>
          <h3>What each agent proposed</h3>
          <ul className="agents">
            {agents.map(({ user_id: id, proposal }) => (
              <li key={id}>
                <strong className="with-avatar">
                  <Avatar id={id} name={nameOf(id)} />
                  {nameOf(id)}’s agent
                </strong>
                {!proposal && <span className="muted">Thinking…</span>}
                {proposal?.problem && <span className="waiting">{proposal.problem}</span>}
                {proposal?.choices.map((choice) => (
                  <span key={choice.destination_id}>
                    {destinationName(choice.destination_id)}:
                    <span className="muted">
                      {' '}
                      {choice.activities.map((a) => activityName(a.activity_id)).join(', ')}
                    </span>
                  </span>
                ))}
              </li>
            ))}
          </ul>
        </>
      )}

      {plan && (
        <>
          <h3>Leading plan: {destinationName(plan.destination_id)}</h3>
          <p>
            {plan.activity_ids.map(activityName).join(', ')}.{' '}
            <span className="muted">
              {money(plan.cost_per_person)} per person, group score {Math.round(plan.group_score)}
            </span>
          </p>
          <ScoreBars
            scores={plan.member_scores.map((s) => ({
              id: s.user_id,
              name: nameOf(s.user_id),
              score: s.satisfaction,
            }))}
          />
          <h3>How the agents answered</h3>
          <ul className="agents">
            {agents.map(({ user_id: id, review }) => (
              <li key={id}>
                <strong className="with-avatar">
                  <Avatar id={id} name={nameOf(id)} />
                  {nameOf(id)}’s agent
                </strong>
                <Review review={review} ended={round.status !== 'in_progress'} />
              </li>
            ))}
          </ul>
        </>
      )}
      {round.problem && <p className="problem">{round.problem}</p>}
    </li>
  )
}

function Review({ review, ended }) {
  const { activityName } = useCatalogue()
  if (!review) return <span className="muted">{ended ? 'No answer needed' : 'Reviewing…'}</span>
  if (review.problem) return <span className="waiting">{review.problem}</span>
  const parts = [
    ['Objects to', review.objections],
    ['Asks for', review.requests],
    ['Gives up', review.gives_up],
  ].filter(([, ids]) => ids.length > 0)
  if (parts.length === 0) return <span>Accepts the plans</span>
  return parts.map(([label, ids]) => (
    <span key={label}>
      {label} {listNames(ids.map(activityName))}
    </span>
  ))
}
