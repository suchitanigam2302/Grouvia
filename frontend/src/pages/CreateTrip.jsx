import { useNavigate, useParams } from 'react-router-dom'

import { api } from '../api/client'
import { Plane } from '../components/Art'
import { PageHead } from '../components/PageHead'
import { TripForm } from '../components/TripForm'

export function CreateTrip() {
  const { groupId } = useParams()
  const navigate = useNavigate()

  return (
    <div className="narrow">
      <PageHead
        title="Plan a trip"
        intro="The agents choose the destination, so you only need dates."
        art={<Plane />}
      />
      <section>
        <TripForm
          label="Create trip"
          onSave={async (data) => {
            const trip = await api.post(`/groups/${groupId}/trips`, data)
            navigate(`/trips/${trip.id}`)
          }}
        />
      </section>
    </div>
  )
}
