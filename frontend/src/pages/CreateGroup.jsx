import { useNavigate } from 'react-router-dom'

import { api } from '../api/client'
import { Problem } from '../components/Feedback'
import { useAction } from '../hooks/useAction'

export function CreateGroup() {
  const navigate = useNavigate()
  const submit = useAction(async (form) => {
    const group = await api.post('/groups', { name: form.get('name') })
    navigate(`/groups/${group.id}`)
  })
  return (
    <div className="narrow">
      <h1>Create a group</h1>
      <p>You can add members in the next step.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit.run(new FormData(event.currentTarget))
        }}
      >
        <label>
          Group name
          <input name="name" maxLength={100} required />
        </label>
        <Problem error={submit.error} />
        <button type="submit" disabled={submit.busy}>
          Create group
        </button>
      </form>
    </div>
  )
}
