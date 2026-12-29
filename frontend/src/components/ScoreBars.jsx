const MIN_MEMBER_SCORE = 50 // display only: the backend decides about consensus

/** One bar per member, so an unhappy member cannot hide behind a good average. */
export function ScoreBars({ scores }) {
  return (
    <>
      <ul className="scores">
        {scores.map(({ id, name, score }) => (
          <li key={id} className={score < MIN_MEMBER_SCORE ? 'low' : undefined}>
            <span className="score-name">{name}</span>
            <span className="track" aria-hidden="true">
              <span className="fill" style={{ width: `${score}%` }} />
            </span>
            <span className="score-value">
              {Math.round(score)}
              <span className="sr-only"> out of 100</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="muted">
        The mark is at {MIN_MEMBER_SCORE}, the lowest score that counts as agreement.
      </p>
    </>
  )
}
