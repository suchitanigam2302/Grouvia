const COLOURS = 5

/** The first letter of a member's name. The same member always has the same colour. */
export function Avatar({ id, name }) {
  return (
    <span className={`avatar c${id % COLOURS}`} aria-hidden="true">
      {name?.trim().charAt(0).toUpperCase()}
    </span>
  )
}
