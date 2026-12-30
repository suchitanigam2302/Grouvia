import { useId, useState } from 'react'

import { EyeIcon, Icon } from './Icon'

/** An input with a round icon. A password can also be shown while typing. */
export function IconField({ label, icon, type = 'text', ...input }) {
  const id = useId()
  const [visible, setVisible] = useState(false)
  const isPassword = type === 'password'
  return (
    <div className="icon-field">
      <span className="icon-ball">
        <Icon name={icon} />
      </span>
      <div className="icon-field-text">
        <label htmlFor={id}>{label}</label>
        <input id={id} type={visible ? 'text' : type} {...input} />
      </div>
      {isPassword && (
        <button
          type="button"
          className="eye"
          aria-label={visible ? 'Hide password' : 'Show password'}
          onClick={() => setVisible(!visible)}
        >
          <EyeIcon crossed={visible} />
        </button>
      )}
    </div>
  )
}
