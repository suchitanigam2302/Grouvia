const PATHS = {
  user: 'M12 12a4.500 4.500 0 1 0 0-9 4.500 4.500 0 0 0 0 9zm-8 8.500c0-4 3.600-6.500 8-6.500s8 2.500 8 6.500c0 .8-.6 1.500-1.500 1.500h-13c-.9 0-1.500-.7-1.500-1.500z',
  mail: 'M4.500 5h15A2.500 2.500 0 0 1 22 7.200l-10 6-10-6A2.500 2.500 0 0 1 4.500 5zM2 9.500l10 6 10-6v7a2.500 2.500 0 0 1-2.500 2.500h-15A2.500 2.500 0 0 1 2 16.500z',
  lock: 'M7 10V7.500a5 5 0 0 1 10 0V10h.5A2.500 2.500 0 0 1 20 12.500v7a2.500 2.500 0 0 1-2.500 2.500h-11A2.500 2.500 0 0 1 4 19.500v-7A2.500 2.500 0 0 1 6.500 10zm2.500 0h5V7.500a2.500 2.500 0 0 0-5 0z',
}

export function Icon({ name }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} fill="currentColor" />
    </svg>
  )
}

export function EyeIcon({ crossed }) {
  return (
    <svg
      className="icon"
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
    >
      <path d="M2 12c4-8 16-8 20 0-4 8-16 8-20 0z" />
      <circle cx="12" cy="12" r="3" />
      {crossed && <path d="M4 20L20 4" />}
    </svg>
  )
}
